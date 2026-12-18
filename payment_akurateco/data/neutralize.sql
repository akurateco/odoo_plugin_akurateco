-- clear the payment_akurateco credentials
UPDATE payment_provider
   SET akurateco_merchant_key = NULL,
       akurateco_test_merchant_key = NULL,
       akurateco_password = NULL;
