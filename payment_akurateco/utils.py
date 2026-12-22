import hashlib
import re
import string
from urllib.parse import urlsplit

from odoo.exceptions import ValidationError

from odoo.addons.payment_akurateco import const

_ASCII_UPPER = str.maketrans(string.ascii_lowercase, string.ascii_uppercase)
_UNSAFE_REFERENCE_CHARACTERS = re.compile(r'[^A-Za-z0-9_-]')
_VALID_REFERENCE = re.compile(r'[A-Za-z0-9_-]+')


class OrderNotFoundError(ValidationError):
    """ The platform answered that it has no payment of the order. """


def calculate_hash(values, password, algorithm, ascii_only=False):
    """ Return the platform hash of the given values.

    The platform signs with sha1(hex(md5|sha256(UPPER(values + password)))): requests are
    upper-cased with Unicode rules (checkout MerchantHashService::calculateHash, mb_strtoupper),
    callbacks with ASCII rules only (checkout MerchantCallbackBuilder::addHash, strtoupper).

    :param list values: The string values to sign, in the platform's order.
    :param str password: The merchant password.
    :param str algorithm: 'md5' or 'sha256'.
    :param bool ascii_only: Whether only the ASCII letters are upper-cased.
    :return: The hexadecimal hash.
    :rtype: str
    """
    raw = ''.join(values) + (password or '')
    raw = raw.translate(_ASCII_UPPER) if ascii_only else raw.upper()
    digest = hashlib.new(algorithm, raw.encode('utf-8')).hexdigest()
    return hashlib.sha1(digest.encode('utf-8')).hexdigest()


def sanitize_reference_prefix(prefix):
    """ Replace every character the platform's status lookup cannot carry by '-'.

    :param str prefix: The reference prefix computed by Odoo.
    :return: The prefix made of [A-Za-z0-9_-] only.
    :rtype: str
    """
    return _UNSAFE_REFERENCE_CHARACTERS.sub('-', prefix)


def is_valid_reference(reference):
    """ Return whether a received reference can be one of this module's.

    Checked before the database search: PostgreSQL raises on a NUL character.

    :param reference: The reference received from outside.
    :return: Whether it is a string made of [A-Za-z0-9_-] only.
    :rtype: bool
    """
    return isinstance(reference, str) and bool(_VALID_REFERENCE.fullmatch(reference))


def is_https_url(url):
    """ Return whether the value is an https:// URL with a host.

    :param url: The value to check.
    :return: Whether it is a string that starts with https:// and names a host.
    :rtype: bool
    """
    if not isinstance(url, str) or not url.lower().startswith('https://'):
        return False
    try:
        return bool(urlsplit(url).hostname)
    except ValueError:  # e.g. an unclosed IPv6 bracket
        return False


def format_api_error(response_data):
    """ Join the platform's error messages: the top-level one, then those of `errors`.

    :param response_data: The decoded error body, if any.
    :return: The messages separated by spaces, or an empty string.
    :rtype: str
    """
    if not isinstance(response_data, dict):
        return ''
    messages = [response_data.get('error_message')]
    errors = response_data.get('errors')
    if isinstance(errors, list):
        messages += [error.get('error_message') for error in errors if isinstance(error, dict)]
    return ' '.join(message for message in messages if isinstance(message, str) and message)


def callback_log_fields(data):
    """ Return the only fields of a callback that may be logged: no payer data or tokens.

    :param dict data: The callback data.
    :return: The order number, id, order status, status, type and reason that are present.
    :rtype: dict
    """
    keys = ('order_number', 'id', 'order_status', 'status', 'type', 'reason')
    return {key: data[key] for key in keys if key in data}


def status_log_fields(data, with_order_amount=False):
    """ Return the only fields of a status result that may be logged: no payer data.

    :param dict data: The status result.
    :param bool with_order_amount: Whether to add the order's amount and currency.
    :return: The payment id, status, reason and order number (and amount and currency) present.
    :rtype: dict
    """
    order = data.get('order') if isinstance(data.get('order'), dict) else {}
    fields = {key: data[key] for key in ('payment_id', 'status', 'reason') if key in data}
    order_keys = ('number', 'amount', 'currency') if with_order_amount else ('number',)
    fields.update({f'order.{key}': order[key] for key in order_keys if key in order})
    return fields


def get_target_state(platform_status):
    """ Return the Odoo transaction state for a platform payment status.

    :param str platform_status: The `status` of a status API result.
    :return: 'done', 'error' or 'pending', or None when the status changes nothing.
    :rtype: str | None
    """
    for state, statuses in const.STATUS_MAPPING.items():
        if platform_status in statuses:
            return state
    return None
