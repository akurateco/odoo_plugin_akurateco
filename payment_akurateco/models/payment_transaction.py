import logging
import pprint
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from odoo import _, api, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare, float_repr, float_round

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment_akurateco import const
from odoo.addons.payment_akurateco import utils as akurateco_utils
from odoo.addons.payment_akurateco.controllers.main import AkuratecoController

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    @api.model
    def _compute_reference(self, provider_code, prefix=None, separator='-', **kwargs):
        """ Override of `payment` to build references the platform can use as order numbers.

        The platform puts the order number unencoded into a URL path, so the prefix keeps only
        [A-Za-z0-9_-]; it answers status requests with the newest payment of the merchant for an
        order number, so the prefix is singularized with the current datetime to stay unique across
        databases that share a merchant.

        :param str provider_code: The code of the provider handling the transaction.
        :param str prefix: The custom prefix used to compute the full reference.
        :param str separator: The custom separator used to separate the prefix from the suffix.
        :return: The unique reference for the transaction.
        :rtype: str
        """
        if provider_code == const.PROVIDER_CODE:
            separator = '-'
            if not prefix:
                prefix = self.sudo()._compute_reference_prefix(provider_code, separator, **kwargs)
            prefix = payment_utils.singularize_reference_prefix(
                prefix=akurateco_utils.sanitize_reference_prefix(prefix or 'tx'),
                separator=separator,
                max_length=const.REFERENCE_PREFIX_MAX_LENGTH,
            )
        return super()._compute_reference(
            provider_code, prefix=prefix, separator=separator, **kwargs
        )

    def _akurateco_format_amount(self):
        """ Return the amount as the platform expects it: currency decimals, dot, no grouping.

        Note: self.ensure_one()

        :return: The formatted amount, e.g. '10.00', or '1000' for a currency without decimals.
        :rtype: str
        """
        self.ensure_one()
        decimal_places = self.currency_id.decimal_places
        return float_repr(
            float_round(self.amount, precision_digits=decimal_places), decimal_places
        )

    def _akurateco_get_return_url(self, outcome):
        """ Return the signed URL the platform sends the customer back to.

        Note: self.ensure_one()

        :param str outcome: 'success' or 'cancel'.
        :return: The return URL with the reference, the outcome and an access token.
        :rtype: str
        """
        self.ensure_one()
        query = urlencode({
            'ref': self.reference,
            'outcome': outcome,
            'access_token': payment_utils.generate_access_token(
                self.reference, self.amount, outcome
            ),
        })
        return_url = urljoin(self.provider_id.get_base_url(), AkuratecoController._return_url)
        return f'{return_url}?{query}'

    def _akurateco_prepare_session_payload(self):
        """ Return the payload of the session request; it carries no customer data.

        Note: self.ensure_one()

        :return: The request payload.
        :rtype: dict
        """
        self.ensure_one()
        provider = self.provider_id
        amount = self._akurateco_format_amount()
        currency = self.currency_id.name
        description = f'Payment {self.reference}'
        return {
            'merchant_key': provider._akurateco_get_merchant_key(),
            'operation': 'purchase',
            'order': {
                'number': self.reference,
                'amount': amount,
                'currency': currency,
                'description': description,
            },
            'success_url': self._akurateco_get_return_url('success'),
            'cancel_url': self._akurateco_get_return_url('cancel'),
            'callback_url': provider.akurateco_callback_url,
            'hash': provider._akurateco_calculate_hash(
                [self.reference, amount, currency, description]
            ),
        }

    def _get_specific_rendering_values(self, processing_values):
        """ Override of `payment` to create the platform session and redirect to its checkout.

        Note: self.ensure_one() from `_get_processing_values`

        :param dict processing_values: The generic and specific processing values of the
                                       transaction.
        :return: The dict of provider-specific rendering values.
        :rtype: dict
        :raise ValidationError: If the platform refuses the session.
        """
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != const.PROVIDER_CODE:
            return res

        _logger.info("Sending the session request of transaction %s.", self.reference)
        try:
            session_data = self.provider_id._akurateco_make_request(
                const.SESSION_ENDPOINT, self._akurateco_prepare_session_payload()
            )
            redirect_url = session_data.get('redirect_url')
            if not redirect_url:
                raise ValidationError(_("The API returned no redirect URL."))
            if not akurateco_utils.is_https_url(redirect_url):
                _logger.warning(
                    "Received an invalid redirect URL for transaction %s.", self.reference
                )
                raise ValidationError(_("The API returned an invalid redirect URL."))
        except ValidationError as error:
            raise ValidationError(_(
                "%(provider)s: The payment could not be started. %(details)s",
                # The payer sees the name the merchant gave the provider, as on the payment form.
                provider=self.provider_id.name,
                details=error.args[0],
            )) from error
        return {
            'api_url': redirect_url,
            'url_params': dict(parse_qsl(urlsplit(redirect_url).query)),
        }

    def _get_tx_from_notification_data(self, provider_code, notification_data):
        """ Override of `payment` to find the transaction by the callback's order number.

        :param str provider_code: The code of the provider that handled the transaction.
        :param dict notification_data: The callback data sent by the platform.
        :return: The transaction if found.
        :rtype: recordset of `payment.transaction`
        :raise ValidationError: If the data match no transaction.
        """
        tx = super()._get_tx_from_notification_data(provider_code, notification_data)
        if provider_code != const.PROVIDER_CODE or len(tx) == 1:
            return tx

        reference = notification_data.get('order_number')
        if not reference:
            raise ValidationError(
                f"{const.PROVIDER_LABEL}: " + _("Received data with missing reference.")
            )
        tx = self.browse()
        if akurateco_utils.is_valid_reference(reference):
            tx = self.search([
                ('reference', '=', reference), ('provider_code', '=', const.PROVIDER_CODE),
            ])
        if not tx:
            raise ValidationError(f"{const.PROVIDER_LABEL}: " + _(
                "No transaction found matching reference %s.", reference
            ))
        return tx

    def _process_notification_data(self, notification_data):
        """ Override of `payment` to apply a platform status result (`const.STATUS_MAPPING`).

        `notification_data` is always a result of the status API: callbacks only trigger a status
        request, because their hash does not cover the status fields.

        Note: self.ensure_one()

        :param dict notification_data: The status result sent by the platform.
        :return: None
        """
        super()._process_notification_data(notification_data)
        if self.provider_code != const.PROVIDER_CODE:
            return

        if not self._akurateco_amount_matches(notification_data.get('order') or {}):
            _logger.warning(
                "Ignored the status of transaction %s: amount or currency mismatch:\n%s",
                self.reference,
                pprint.pformat(akurateco_utils.status_log_fields(
                    notification_data, with_order_amount=True
                )),
            )
            return

        platform_status = notification_data.get('status')
        target_state = akurateco_utils.get_target_state(platform_status)
        if target_state is None:
            _logger.info(
                "Ignored the status %s of transaction %s.", platform_status, self.reference
            )
            return

        if target_state == 'done':
            updated_txs = self._set_done()
        elif target_state == 'error':
            reason = notification_data.get('reason')
            updated_txs = self._set_error(
                _("Payment declined: %s", reason) if reason else _("Payment declined.")
            )
        elif self.state == 'draft':
            updated_txs = self._set_pending()
        else:
            updated_txs = self.browse()
        # The settled payment keeps its id even if a newer payment of the order is reported.
        if updated_txs and notification_data.get('payment_id'):
            updated_txs.provider_reference = notification_data['payment_id']

    def _akurateco_amount_matches(self, order_data):
        """ Return whether the platform's order amount and currency are the transaction's.

        The amounts are compared as numbers: the platform may format them differently.

        Note: self.ensure_one()

        :param dict order_data: The `order` object of a status result.
        :return: Whether the amount equals the transaction amount at the currency's precision and
                 the currency code is the transaction's.
        :rtype: bool
        """
        self.ensure_one()
        try:
            same_amount = float_compare(
                float(order_data.get('amount')), self.amount,
                precision_digits=self.currency_id.decimal_places,
            ) == 0
        # No number; or 'nan', 'inf' and values near the float limit, on which float_compare raises.
        except (TypeError, ValueError, OverflowError):
            return False
        return same_amount and order_data.get('currency') == self.currency_id.name

    def _akurateco_sync_from_provider(self):
        """ Request the platform's status of this transaction's order and apply it.

        Used for every valid callback and for the customer's return; a callback's own status fields
        are never applied because its hash does not cover them.

        Note: self.ensure_one()

        :return: Whether the status was obtained; False when the request failed or the body has no
                 `status` or no `order` object.
        :rtype: bool
        :raise OrderNotFoundError: If the platform has no payment of this order.
        """
        self.ensure_one()
        provider = self.provider_id
        payload = {
            'merchant_key': provider._akurateco_get_merchant_key(),
            'order_id': self.reference,
            'hash': provider._akurateco_calculate_hash([self.reference]),
        }
        try:
            status_data = provider._akurateco_make_request(const.STATUS_ENDPOINT, payload)
        except ValidationError as error:
            # The API helper already logged the cause; one line per failed request is enough.
            _logger.warning(
                "Unable to obtain the status of transaction %s: %s", self.reference, error
            )
            if isinstance(error, akurateco_utils.OrderNotFoundError):
                raise
            return False
        _logger.info(
            "Received the status of transaction %s:\n%s",
            self.reference, pprint.pformat(akurateco_utils.status_log_fields(status_data)),
        )
        order_data = status_data.get('order')
        if not status_data.get('status') or not isinstance(order_data, dict):
            _logger.warning("Received an invalid status of transaction %s.", self.reference)
            return False
        if order_data.get('number') != self.reference:
            _logger.warning(
                "Ignored a status of order %s for transaction %s.",
                order_data.get('number'), self.reference,
            )
            return True
        self._handle_notification_data(const.PROVIDER_CODE, status_data)
        return True
