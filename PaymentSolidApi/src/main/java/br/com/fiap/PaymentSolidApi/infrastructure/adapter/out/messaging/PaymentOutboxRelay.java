package br.com.fiap.PaymentSolidApi.infrastructure.adapter.out.messaging;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.rabbit.connection.CorrelationData;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.core.MessageBuilder;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.amqp.core.MessageProperties;
import org.springframework.amqp.core.MessageDeliveryMode;
import io.micrometer.core.instrument.MeterRegistry;
import tools.jackson.core.type.TypeReference;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.json.JsonMapper;
import io.opentelemetry.api.trace.propagation.W3CTraceContextPropagator;
import io.opentelemetry.context.Context;
import io.opentelemetry.context.Scope;
import io.opentelemetry.context.propagation.TextMapGetter;

import java.time.Duration;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ThreadLocalRandom;
import java.util.concurrent.TimeUnit;
import java.util.Map;

/**
 * Publicação posterior ao commit do pagamento. A entrega pode se repetir:
 * se o broker aceitou e a API caiu antes de marcar PUBLISHED_AT, haverá reenvio.
 * O consumidor precisa reconhecer eventId e proteger seu efeito no próprio banco.
 */
@Component
@ConditionalOnProperty(name = "app.outbox.enabled", havingValue = "true", matchIfMissing = true)
public class PaymentOutboxRelay {

    private static final TypeReference<Map<String, String>> TRACE_CONTEXT_TYPE = new TypeReference<>() { };
    private static final TextMapGetter<Map<String, String>> TRACE_CONTEXT_GETTER = new TextMapGetter<>() {
        @Override
        public Iterable<String> keys(Map<String, String> carrier) {
            return carrier.keySet();
        }

        @Override
        public String get(Map<String, String> carrier, String key) {
            return carrier.get(key);
        }
    };

    private static final Logger logger = LoggerFactory.getLogger(PaymentOutboxRelay.class);
    private final PaymentOutboxRepository outbox;
    private final RabbitTemplate rabbitTemplate;
    private final JsonMapper objectMapper;
    private final String exchange;
    private final String routingKey;
    private final long confirmTimeoutMillis;
    private final io.micrometer.core.instrument.Counter publishFailures;

    public PaymentOutboxRelay(PaymentOutboxRepository outbox, RabbitTemplate rabbitTemplate,
                              JsonMapper objectMapper,
                              MeterRegistry meterRegistry,
                              @Value("${app.rabbitmq.exchange.payment}") String exchange,
                              @Value("${app.rabbitmq.routingkey.receipt}") String routingKey,
                              @Value("${app.outbox.confirm-timeout:5000}") long confirmTimeoutMillis) {
        this.outbox = outbox;
        this.rabbitTemplate = rabbitTemplate;
        this.objectMapper = objectMapper;
        this.exchange = exchange;
        this.routingKey = routingKey;
        if (confirmTimeoutMillis <= 0 || confirmTimeoutMillis > 10000) {
            throw new IllegalArgumentException("Timeout de confirmação deve estar entre 1 e 10000 ms");
        }
        this.confirmTimeoutMillis = confirmTimeoutMillis;
        this.publishFailures = meterRegistry.counter("payment.outbox.publish.failures");
        this.rabbitTemplate.setReturnsCallback(returned -> logger.warn(
                "RabbitMQ devolveu publicação sem rota: exchange={}, routingKey={}, reply={}",
                returned.getExchange(), returned.getRoutingKey(), returned.getReplyText()));
        meterRegistry.gauge("payment.outbox.pending", outbox, PaymentOutboxRepository::pendingCount);
        meterRegistry.gauge("payment.outbox.oldest.pending.seconds", outbox,
                PaymentOutboxRepository::oldestPendingAgeSeconds);
    }

    @EventListener(ApplicationReadyEvent.class)
    public void drainAfterStartup() {
        publishBatch();
    }

    @Scheduled(fixedDelayString = "${app.outbox.poll-interval:1000}")
    public synchronized void publishBatch() {
        // synchronized coordena chamadas só nesta JVM. A coordenação entre réplicas
        // vem da reserva transacional no PostgreSQL, não deste modificador Java.
        for (OutboxMessage message : outbox.claimBatch(1)) {
            try {
                publish(message);
                outbox.markPublished(message.eventId(), message.attemptCount());
            } catch (Exception exception) {
                publishFailures.increment();
                Duration delay = retryDelay(message.attemptCount());
                if (exception instanceof InterruptedException) Thread.currentThread().interrupt();
                outbox.scheduleRetry(message.eventId(), message.attemptCount(), delay, exception.getClass().getSimpleName());
                logger.warn("Falha ao publicar evento {}. Nova tentativa em {} ms.",
                        message.eventId(), delay.toMillis());
            }
        }
    }

    private void publish(OutboxMessage event) throws Exception {
        CorrelationData correlation = new CorrelationData(event.eventId().toString());
        Message message = MessageBuilder.withBody(event.payload().getBytes(StandardCharsets.UTF_8))
                .setContentType(MessageProperties.CONTENT_TYPE_JSON)
                .setMessageId(event.eventId().toString())
                .setDeliveryMode(MessageDeliveryMode.PERSISTENT)
                .build();
        // O agente OpenTelemetry instrumenta o envio e a entrega AMQP. Restaurar
        // o pai antes do send mantém a ligação HTTP -> outbox -> RabbitMQ -> Receipt.
        Context parentContext = extractTraceContext(event.traceContext());
        try (Scope ignored = parentContext.makeCurrent()) {
            rabbitTemplate.send(exchange, routingKey, message, correlation);
        }

        CorrelationData.Confirm confirm = correlation.getFuture()
                .get(confirmTimeoutMillis, TimeUnit.MILLISECONDS);
        // Confirm é a resposta do broker à publicação; não confirma recibo gerado.
        // Um ACK pode coexistir com retorno sem rota: verificamos as duas condições.
        if (!confirm.ack()) {
            throw new IllegalStateException("RabbitMQ rejeitou a publicação: " + confirm.reason());
        }
        if (correlation.getReturned() != null) {
            throw new IllegalStateException("RabbitMQ não encontrou uma fila para a mensagem publicada");
        }
    }

    private Context extractTraceContext(String serializedTraceContext) {
        if (serializedTraceContext == null || serializedTraceContext.isBlank()) {
            return Context.root();
        }
        try {
            Map<String, String> carrier = objectMapper.readValue(serializedTraceContext, TRACE_CONTEXT_TYPE);
            return W3CTraceContextPropagator.getInstance().extract(Context.root(), carrier, TRACE_CONTEXT_GETTER);
        } catch (JacksonException exception) {
            logger.warn("Contexto de trace inválido no outbox {}; publicação seguirá sem correlação.",
                    serializedTraceContext, exception);
            return Context.root();
        }
    }

    private Duration retryDelay(int attempt) {
        // Backoff espaça novas tentativas; jitter evita réplicas repetindo em sincronia.
        // A intenção permanece no banco e a idade do outbox revela o atraso ao operador.
        long exponential = Math.min(300_000L, 1_000L << Math.min(attempt, 8));
        long jittered = (long) (exponential * ThreadLocalRandom.current().nextDouble(0.75, 1.25));
        return Duration.ofMillis(jittered);
    }
}
