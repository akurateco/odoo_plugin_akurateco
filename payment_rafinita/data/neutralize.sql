-- clear the payment_rafinita credentials
UPDATE payment_provider
   SET rafinita_merchant_key = NULL,
       rafinita_test_merchant_key = NULL,
       rafinita_password = NULL;
