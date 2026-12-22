import hmac
import logging
import pprint

from werkzeug.exceptions import Forbidden, ServiceUnavailable

from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment_akurateco import const
from odoo.addons.payment_akurateco import utils as akurateco_utils

_logger = logging.getLogger(__name__)


class AkuratecoController(http.Controller):
    _return_url = '/payment/akurateco/return'
    _webhook_url = '/payment/akurateco/webhook'

    @http.route(_webhook_url, type='http', auth='public', methods=['POST'], csrf=False)
    def akurateco_webhook(self, **data):
        """ Process a platform callback: check its hash, then apply the platform's status.

        The callback hash does not cover the status fields, so the callback only triggers a signed
        status request.

        :param dict data: The callback data (form-urlencoded).
        :return: An empty string to acknowledge the callback.
        :rtype: str
        :raise Forbidden: If the hash is missing or invalid.
        :raise ServiceUnavailable: If the status could not be obtained, so the platform retries.
        """
        _logger.info(
            "Notification received from the platform with data:\n%s",
            pprint.pformat(akurateco_utils.callback_log_fields(data)),
        )
        try:
            tx_sudo = request.env['payment.transaction'].sudo()._get_tx_from_notification_data(
                const.PROVIDER_CODE, data
            )
        except ValidationError as error:  # Acknowledge the notification to avoid getting spammed.
            # A routine case (another database's or an old order): no traceback. The message holds
            # the posted order number: repr() keeps a forged line break from starting a log line.
            _logger.warning(
                "Unable to handle the notification data; skipping to acknowledge: %r", str(error)
            )
            return ''

        self._verify_notification_hash(data, tx_sudo)
        try:
            status_obtained = tx_sudo._akurateco_sync_from_provider()
        except akurateco_utils.OrderNotFoundError:
            status_obtained = False
        if not status_obtained:
            raise ServiceUnavailable()
        return ''

    @http.route(_return_url, type='http', auth='public', methods=['GET'])
    def akurateco_return(self, ref=None, outcome=None, access_token=None, **data):
        """ Process the customer's return from the hosted checkout.

        A customer who left the checkout without paying, or whose order has no payment on the
        platform, goes back to the transaction's landing route
        (for an invoice, its portal page, where Pay Now is still offered); any other return goes to
        Odoo's payment status page.

        :param str ref: The transaction reference.
        :param str outcome: 'success' or 'cancel', set by the URL the platform used.
        :param str access_token: The token that signs the reference, the amount and the outcome.
        :return: A redirect to the invoice (cancelled checkout) or to the payment status page.
        """
        tx_sudo = request.env['payment.transaction'].sudo()
        if akurateco_utils.is_valid_reference(ref):
            tx_sudo = tx_sudo.search([
                ('provider_code', '=', const.PROVIDER_CODE), ('reference', '=', ref),
            ], limit=1)
        # A non-ASCII token is invalid; consteq would raise TypeError (a 500) on it.
        if tx_sudo and access_token and access_token.isascii() and payment_utils.check_access_token(
            access_token, tx_sudo.reference, tx_sudo.amount, outcome
        ):
            may_be_paid = outcome == 'success'
            try:
                tx_sudo._akurateco_sync_from_provider()
            except akurateco_utils.OrderNotFoundError:
                # The payer can read the success URL on the checkout before paying.
                may_be_paid = False
            if tx_sudo.state == 'draft':
                if may_be_paid:
                    tx_sudo._set_pending()
                elif tx_sudo.landing_route:
                    return request.redirect(tx_sudo.landing_route)
        return request.redirect('/payment/status')

    @staticmethod
    def _verify_notification_hash(notification_data, tx_sudo):
        """ Check that the callback hash matches the one computed from its data.

        :param dict notification_data: The callback data.
        :param recordset tx_sudo: The sudoed transaction referenced by the callback.
        :return: None
        :raise Forbidden: If the hash is missing or does not match.
        """
        received_hash = notification_data.get('hash')
        if not received_hash:
            _logger.warning("Received notification with missing hash.")
            raise Forbidden()

        expected_hash = tx_sudo.provider_id._akurateco_calculate_hash([
            notification_data.get('id', ''),
            notification_data.get('order_number', ''),
            notification_data.get('order_amount', ''),
            notification_data.get('order_currency', ''),
            notification_data.get('order_description', ''),
        ], ascii_only=True)
        # Bytes, so that a non-ASCII hash is refused instead of raising TypeError (a 500).
        if not hmac.compare_digest(received_hash.encode(), expected_hash.encode()):
            _logger.warning("Received notification with invalid hash.")
            raise Forbidden()
