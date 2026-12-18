{
    # The Odoo Apps Store allows at most 25 characters.
    'name': "Akurateco Payments",
    'version': '18.0.1.0.0',
    'category': 'Accounting/Payment Providers',
    'sequence': 350,
    'summary': "Accept online payments through the Akurateco hosted checkout.",
    # The store asks the manifest to state the external service and the data sent to it; Odoo shows
    # static/description/index.html instead of this text.
    'description': """
Requires an Akurateco merchant account. Customers pay on the Akurateco hosted checkout and enter
their card details there, never in Odoo. For each payment Odoo sends Akurateco the merchant key,
the payment reference, amount, currency and description, the return and callback addresses of the
database and a hash signed with the password; no customer name, email, address or phone. Customers
cannot start a payment while the provider is disabled, and Odoo contacts Akurateco only about
payments made through it. Akurateco's privacy statement: https://akurateco.com/privacy-statement
""",
    # Without an author Odoo shows "Odoo S.A." (odoo/modules/module.py _DEFAULT_MANIFEST).
    'author': "Akurateco",
    'website': "https://akurateco.com",
    'support': "support@akurateco.atlassian.net",
    # The cover, then the screenshot the store shows big: its name ends with _screenshot.
    'images': [
        'static/description/banner.png',
        'static/description/portal_payment_screenshot.png',
    ],
    'depends': ['payment'],
    'data': [
        'views/payment_akurateco_templates.xml',
        'views/payment_form_templates.xml',
        'views/payment_provider_views.xml',
        'data/payment_method_data.xml',
        'data/payment_provider_data.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'license': 'LGPL-3',
}
