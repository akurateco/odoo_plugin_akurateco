PROVIDER_CODE = 'akurateco'
# The code label: Odoo lists the provider type and names the accounting payment method with it.
# The payer sees the provider's own name instead (views/payment_form_templates.xml).
PROVIDER_LABEL = "Akurateco"

HASH_ALGORITHMS = [('md5', "MD5"), ('sha256', "SHA256")]
DEFAULT_HASH_ALGORITHM = 'md5'

# The codes of the payment methods to activate when the provider is activated.
DEFAULT_PAYMENT_METHOD_CODES = {
    'akurateco',
    'akurateco_visa',
    'akurateco_mastercard',
    'akurateco_mada',
}

SESSION_ENDPOINT = '/api/v1/session'
STATUS_ENDPOINT = '/api/v1/payment/status'
# The platform's `error_code` of a status request for an order that has no payment.
ORDER_NOT_FOUND_ERROR_CODE = 101000
API_TIMEOUT = 10  # seconds, for the session and the status requests

# Platform payment statuses of the status API mapped to Odoo transaction states; any other status
# (refund, reversal, void, chargeback, unknown) changes nothing.
STATUS_MAPPING = {
    'done': ('settled',),
    'error': ('decline',),
    'pending': ('pending', '3ds', 'redirect', 'prepare'),
}

REFERENCE_PREFIX_MAX_LENGTH = 200  # room for Odoo's suffixes within the platform's 255
