# Akurateco Payments for Odoo 18

Odoo module `payment_akurateco` that adds Akurateco as a payment provider. Customers click Pay Now
on an invoice, pay on the Akurateco hosted checkout, and Odoo marks the payment and the invoice
automatically.

- Odoo 18.0, Community or Enterprise, self-hosted or Odoo.sh (Odoo Online cannot run custom
  modules).
- Depends only on `payment`; works with the Invoicing or Accounting app.
- License: LGPL-3.

## How it works

1. Pay Now on the invoice portal redirects the customer to the Akurateco hosted checkout. Card
   details are entered there, never in Odoo.
2. Akurateco sends the payment result to `https://<your Odoo>/payment/akurateco/webhook`; the
   module checks the hash and updates the transaction.
3. When the customer comes back, Odoo asks the Akurateco status API for the payment status, so the
   invoice is updated even if the callback is late.

Odoo sends Akurateco the merchant key, the payment reference, amount, currency and description,
the return and callback addresses and a hash signed with the password. No customer name, email,
address or phone. Akurateco's privacy statement: https://akurateco.com/privacy-statement

## Installation

1. Copy the `payment_akurateco` folder of branch `18.0` into your Odoo addons path (Odoo.sh: add
   this repository as a submodule) and restart Odoo. Details: [INSTALL.md](INSTALL.md).
2. Settings ▸ Activate the developer mode, then Apps ▸ Update Apps List.
3. In Apps remove the "Apps" filter, search for "Akurateco Payments" and click Activate.

## Configuration

1. Invoicing ▸ Configuration ▸ Online Payments ▸ Payment Providers ▸ Akurateco.
2. Credentials tab: Checkout URL (`https://…`), Merchant Key, Test Merchant Key, Password, Hash
   Algorithm (MD5 or SHA256).
3. Tick the data consent box under the data notice (required for Test Mode and Enabled).
4. State "Test Mode" while testing (uses the Test Merchant Key), "Enabled" for real payments.
5. Tick Published, check the Payment Journal on the Configuration tab and save.

Odoo must be reachable from the internet over HTTPS: set `web.base.url` to the public address and
`web.base.url.freeze` = `True`; behind a reverse proxy run Odoo with `proxy_mode = True`.

Full guide: [INSTALL.md](INSTALL.md).

## Limitations

- Refunds are made in Akurateco, not from Odoo; record them in Odoo by hand.
- Turn off the thank-you page in your Akurateco checkout settings, otherwise the customer does not
  return to Odoo after paying.
- Once payments exist, Odoo does not allow uninstalling the module.

## Support

support@akurateco.atlassian.net · https://akurateco.com
