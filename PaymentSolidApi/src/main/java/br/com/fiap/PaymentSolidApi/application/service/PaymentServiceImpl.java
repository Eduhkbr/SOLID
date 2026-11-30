package br.com.fiap.PaymentSolidApi.application.service;

import br.com.fiap.PaymentSolidApi.application.domain.exception.PaymentNotFoundException;
import br.com.fiap.PaymentSolidApi.application.domain.model.Payment;
import br.com.fiap.PaymentSolidApi.application.port.in.PaymentService;
import br.com.fiap.PaymentSolidApi.application.port.out.PaymentEventPublisherPort;
import br.com.fiap.PaymentSolidApi.application.port.out.PaymentRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Optional;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Roteiro da aula: o controller traduz HTTP; este caso de uso coordena o negócio.
 * O proxy transacional do Spring envolve as chamadas públicas feitas ao bean.
 * JPA (pagamento) e JDBC (outbox) usam o mesmo banco e a mesma transação local:
 * ou ambos são confirmados, ou ambos voltam atrás. RabbitMQ participa depois.
 */
@Service
public class PaymentServiceImpl implements PaymentService {

    private static final Logger logger = LoggerFactory.getLogger(PaymentServiceImpl.class);

    private final PaymentRepository paymentRepository;
    private final PaymentEventPublisherPort paymentEventPublisher;

    public PaymentServiceImpl(PaymentRepository paymentRepository, PaymentEventPublisherPort paymentEventPublisher) {
        this.paymentEventPublisher = paymentEventPublisher;
        this.paymentRepository = paymentRepository;
    }

    @Override
    @Transactional
    public Payment create(Payment payment) {
        logger.info("Iniciando criação de pagamento: {}", payment);
        Payment savedPayment = paymentRepository.save(payment);
        logger.info("Pagamento criado com sucesso: {}", savedPayment.getId());
        // O adapter desta porta grava uma intenção no outbox; não envia ao broker aqui.
        // Por isso a API pode aceitar um pagamento mesmo com o RabbitMQ indisponível.
        paymentEventPublisher.publishPaymentStateChangedEvent(savedPayment);
        return savedPayment;
    }

    @Override
    public Optional<Payment> findById(UUID id) {
        logger.info("Buscando pagamento por ID: {}", id);
        Optional<Payment> result = paymentRepository.findById(id);
        if (result.isPresent()) {
            logger.info("Pagamento encontrado: {}", id);
        } else {
            logger.warn("Pagamento não encontrado: {}", id);
        }
        return result;
    }

    @Override
    @Transactional
    public Payment refundPayment(UUID id) {
        logger.info("Iniciando estorno de pagamento: {}", id);
        // O lock no PostgreSQL coordena inclusive réplicas em JVMs diferentes.
        // Dois pedidos simultâneos não devem aplicar o mesmo estorno duas vezes.
        paymentRepository.lock(id);
        Payment payment = paymentRepository.findById(id)
                .orElseThrow(() -> new PaymentNotFoundException(id.toString()));
        payment.refund();
        Payment refunded = paymentRepository.save(payment);
        paymentEventPublisher.publishPaymentStateChangedEvent(refunded);
        logger.info("Pagamento estornado com sucesso: {}", id);
        return refunded;
    }
}
