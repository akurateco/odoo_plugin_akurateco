# Akurateco Payments for Odoo 18 — installation

The module `payment_akurateco` adds Akurateco as a payment provider to Odoo 18. Your customers pay
invoices on the Akurateco hosted checkout; Odoo marks the payment and the invoice automatically.

## Requirements

- Odoo 18.0, Community or Enterprise, installed on your own server or on Odoo.sh.
  Odoo Online cannot run custom Python modules and cannot use this module.
- The Invoicing (or Accounting) app.
- Your Akurateco credentials: checkout URL, merchant key, test merchant key, password and the hash
  algorithm (MD5 or SHA256) set for your account.
- Odoo reachable from the internet over HTTPS: Akurateco sends payment results to it.
- Outbound HTTPS access from the Odoo server to your Checkout URL: after every payment result and
  every customer return, Odoo asks the Akurateco status API for the payment status.

## Installation

The module is the `payment_akurateco` folder of the repository
https://github.com/akurateco/odoo_plugin_akurateco, branch `18.0`. Put that folder, not the
repository itself, into a folder of your Odoo addons path:

- Self-hosted, with git:
  ```
  git clone -b 18.0 https://github.com/akurateco/odoo_plugin_akurateco.git
  cp -r odoo_plugin_akurateco/payment_akurateco /mnt/extra-addons/
  ```
  (`/mnt/extra-addons` is an example; use a folder listed in `addons_path` of your Odoo
  configuration.)
- Self-hosted, without git: on GitHub choose the branch `18.0`, then Code ▸ Download ZIP. The zip
  holds a folder `odoo_plugin_akurateco-18.0`; copy the `payment_akurateco` folder inside it into
  your addons path.
- Odoo.sh: add the repository as a submodule of your branch
  (`git submodule add -b 18.0 https://github.com/akurateco/odoo_plugin_akurateco.git`), commit and
  push; Odoo.sh adds the submodule's folders to the addons path and rebuilds the branch.

Then:

1. Make sure the user Odoo runs as can read the copied folder.
2. Restart Odoo (Odoo.sh restarts by itself after the build).
3. Activate the developer mode (Settings ▸ Developer Tools ▸ Activate the developer mode).
4. Apps ▸ Update Apps List ▸ Update.
5. Apps opens with the "Apps" filter, which hides this module because it is not an application:
   remove the "Apps" filter from the search bar, search for "Akurateco Payments" and click
   Activate.

## Configuration

1. Invoicing ▸ Configuration ▸ Online Payments ▸ Payment Providers ▸ Akurateco.
2. Credentials tab: fill in Checkout URL (the one Akurateco gave you; it must start with
   `https://`), Merchant Key, Test Merchant Key, Password and Hash Algorithm.
3. Read the data notice under the credentials and tick the consent box below it. Without it Odoo
   does not save the provider in Test Mode or Enabled.
4. Set State to "Test Mode" while testing and to "Enabled" for real payments. Test Mode uses the
   Test Merchant Key; Enabled uses the Merchant Key.
5. Tick Published so that customers see the provider.
6. Configuration tab: check the Payment Journal (a bank journal) where Odoo records the payments.
7. Save. Customers now see "Online payment" ("Secured by Akurateco") when they click Pay Now on an
   invoice.

Customers see the provider's name on the payment form, on payment receipts and in error messages.
If you rename the provider and your portal has several languages, set the name in each of them (the
language button next to the field). The provider's image shows in the back office only. Odoo has
one accounting payment method for all Akurateco providers of the database: with several of them
(for example one per company), receipts show the name saved last.

After a successful payment the invoice shows "Paid" in Odoo Community and the Invoicing app. With the
Accounting app (Enterprise) it shows "In Payment" until the payment is reconciled with the bank
statement; this is Odoo's accounting setting, not the module's.

## Callback URL

The provider form shows a read-only Callback URL (`https://<your Odoo>/payment/akurateco/webhook`).
The module sends it with every payment, so usually nothing has to be set on the Akurateco side. If
your payments stay "pending" although Akurateco shows them paid, send this URL to Akurateco support
and ask them to set it as the notification URL of your merchant account.

## Base URL and proxy

- Odoo builds the callback and return addresses from the system parameter `web.base.url`. Set it to
  your public HTTPS address and add the system parameter `web.base.url.freeze` = `True`, otherwise
  Odoo rewrites it each time an administrator logs in from another address.
- Behind a reverse proxy, start Odoo with `proxy_mode = True` and make the proxy pass the
  `X-Forwarded-Host` and `X-Forwarded-Proto` headers.
- If one Odoo server hosts several databases, set `dbfilter` so that every host name opens exactly
  one database: payment results arrive without a login session.

## Test mode

- A provider in Test Mode is not published by default: tick Published to see it on the invoice page.
- Use the test cards Akurateco gives you.
- Neutralized copies of the database lose the Akurateco credentials automatically: Odoo.sh staging
  builds, and duplicates made in the database manager with "Neutralize" ticked. Other copies keep
  them.

## Platform settings

- No thank-you page on your Akurateco checkout settings: with a thank-you page the customer does not
  come back to Odoo after paying, and only Akurateco's payment result updates the invoice. Ask
  Akurateco to leave it off.

## Limitations

- Refunds are not made from Odoo. Make them in Akurateco and record them in Odoo by hand.
- If Akurateco's payment result never reaches Odoo and the customer closed the browser before coming
  back, the payment stays in "draft": the invoice still offers Pay Now and the customer may pay
  twice. Compare Akurateco's payments with Odoo and refund a duplicate in Akurateco.
- If the customer came back but neither the return nor the payment result could confirm the payment,
  the payment stays "pending": the invoice hides Pay Now and Odoo 18 has no button to clear it.
  Register the payment on the invoice by hand when Akurateco shows it paid; otherwise ask your Odoo
  administrator to cancel the transaction.
- Once payments exist, Odoo does not let you uninstall the module.
