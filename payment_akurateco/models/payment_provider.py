import logging
import pprint
from urllib.parse import urljoin

import requests

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.payment_akurateco import const
from odoo.addons.payment_akurateco import utils as akurateco_utils
from odoo.addons.payment_akurateco.controllers.main import AkuratecoController

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[(const.PROVIDER_CODE, const.PROVIDER_LABEL)],
        ondelete={const.PROVIDER_CODE: 'set default'},
    )
    akurateco_checkout_url = fields.Char(
        string="Akurateco Checkout URL",
        help="The checkout URL Akurateco gave you, starting with https://.",
        required_if_provider=const.PROVIDER_CODE,
    )
    akurateco_merchant_key = fields.Char(
        string="Akurateco Merchant Key",
        help="The merchant key used when the provider is enabled.",
    )
    akurateco_test_merchant_key = fields.Char(
        string="Akurateco Test Merchant Key", help="The merchant key used in test mode.",
    )
    akurateco_password = fields.Char(
        string="Akurateco Password",
        required_if_provider=const.PROVIDER_CODE,
        groups='base.group_system',
    )
    akurateco_hash_algorithm = fields.Selection(
        string="Akurateco Hash Algorithm",
        help="The algorithm set for your merchant account on Akurateco.",
        selection=const.HASH_ALGORITHMS,
        default=const.DEFAULT_HASH_ALGORITHM,
        required_if_provider=const.PROVIDER_CODE,
    )
    # The Odoo Apps Store asks for the user's consent to the data sent to the external service.
    akurateco_data_consent = fields.Boolean(
        string="Akurateco Data Consent",
        help="Required before the provider can be set to Test Mode or Enabled.",
        copy=False,
    )
    akurateco_callback_url = fields.Char(
        string="Akurateco Callback URL",
        help="The address Akurateco sends payment results to.",
        compute='_compute_akurateco_callback_url',
    )

    # === COMPUTE METHODS === #

    @api.depends('code')
    def _compute_akurateco_callback_url(self):
        for provider in self:
            provider.akurateco_callback_url = (
                urljoin(provider.get_base_url(), AkuratecoController._webhook_url)
                if provider.code == const.PROVIDER_CODE else False
            )

    # === CONSTRAINT METHODS === #

    @api.constrains('akurateco_checkout_url')
    def _check_akurateco_checkout_url_is_https(self):
        """ Require an https:// checkout URL with a host: the status result is protected only by
        TLS.
        """
        for provider in self.filtered(lambda p: p.code == const.PROVIDER_CODE):
            url = (provider.akurateco_checkout_url or '').strip()
            if url and not akurateco_utils.is_https_url(url):
                raise ValidationError(_(
                    "%s: The Checkout URL must start with https://.", provider.name
                ))

    def _check_required_if_provider(self):
        """ Override of `payment` to require the merchant key that the provider's state uses, and
        credentials that are more than spaces, and to name the provider and the fields as the
        merchant sees them.

        Core makes provider-specific fields required in `enabled` and `test` alike; the platform
        has a separate key for each state. Core also counts spaces as a value, and names fields by
        their model labels, which carry the code label. This check runs first, so core finds
        nothing missing for this provider.
        """
        for provider in self.filtered(
            lambda p: p.code == const.PROVIDER_CODE and p.state != 'disabled'
        ):
            required = {
                'akurateco_checkout_url',
                'akurateco_password',
                'akurateco_hash_algorithm',
                'akurateco_merchant_key' if provider.state == 'enabled'
                else 'akurateco_test_merchant_key',
            }
            missing = [  # in the order of the form
                name for name in self._fields
                if name in required and not (provider[name] or '').strip()
            ]
            if missing:
                labels = [self._akurateco_form_label(name) for name in missing]
                raise ValidationError(_(
                    "%(provider)s: The following fields must be filled: %(fields)s",
                    provider=provider.name, fields=", ".join(labels),
                ))
            if not provider.akurateco_data_consent:
                raise ValidationError(_(
                    "%s: Tick the data consent box before setting the provider to Test Mode or"
                    " Enabled.", provider.name
                ))
        super()._check_required_if_provider()

    def _akurateco_form_label(self, field_name):
        """ Return the label the provider form shows: the model label without the code label.

        :param str field_name: The name of a field of this module.
        :return: The label, e.g. "Checkout URL" for "Akurateco Checkout URL".
        :rtype: str
        """
        description = self.env['ir.model.fields']._get(self._name, field_name).field_description
        return description.removeprefix(f"{const.PROVIDER_LABEL} ")

    # === CRUD METHODS === #

    def write(self, values):
        """ Override of `payment` to name the accounting payment method after a renamed provider.

        Payment receipts print the accounting payment method, which Odoo names after the code
        label; the provider's journal payment method lines get the name as core names them.
        """
        result = super().write(values)
        if 'name' in values:
            self.filtered(lambda p: p.code == const.PROVIDER_CODE)._akurateco_name_payment_method()
        return result

    def _update_field_translations(self, field_name, translations, digest=None, source_lang=None):
        """ Override of `base` to follow a name saved with the language button, which bypasses
        `write`. """
        result = super()._update_field_translations(
            field_name, translations, digest=digest, source_lang=source_lang
        )
        if field_name == 'name':
            self.filtered(lambda p: p.code == const.PROVIDER_CODE)._akurateco_name_payment_method()
        return result

    def _akurateco_name_payment_method(self):
        """ Give the accounting payment method of the code the provider's name in every installed
        language, and the providers' journal payment method lines their names. The method is one
        per code for the whole database: with several providers the last one wins.

        :return: None
        """
        method_lines = self.env.get('account.payment.method.line')
        # The journal lines know their provider only with account_payment, not with account alone.
        if not self or method_lines is None or 'payment_provider_id' not in method_lines._fields:
            return
        method = self.env['account.payment.method'].sudo().search(
            [('code', '=', const.PROVIDER_CODE)], limit=1
        )
        last = self[-1]
        method.update_field_translations('name', {
            lang: last.with_context(lang=lang).name
            for lang, _label in self.env['res.lang'].get_installed()
        })
        for provider in self:
            method_lines.sudo().search([
                ('payment_provider_id', '=', provider.id),
            ]).name = provider.name

    # === BUSINESS METHODS === #

    def _get_default_payment_method_codes(self):
        """ Override of `payment` to return the default payment method codes. """
        default_codes = super()._get_default_payment_method_codes()
        if self.code != const.PROVIDER_CODE:
            return default_codes
        return const.DEFAULT_PAYMENT_METHOD_CODES

    def _akurateco_get_merchant_key(self):
        """ Return the merchant key of the provider's state: the test key in Test Mode.

        Note: self.ensure_one()

        :return: The test merchant key in test mode, the merchant key otherwise.
        :rtype: str
        """
        self.ensure_one()
        if self.state == 'test':
            return self.akurateco_test_merchant_key
        return self.akurateco_merchant_key

    def _akurateco_calculate_hash(self, values, ascii_only=False):
        """ Return the platform hash of the values with the provider's password and algorithm.

        Note: self.ensure_one()

        :param list values: The string values to sign, in the platform's order.
        :param bool ascii_only: Whether only the ASCII letters are upper-cased (callbacks).
        :return: The hexadecimal hash.
        :rtype: str
        """
        self.ensure_one()
        # A disabled provider may have no algorithm; a late notification still needs a hash.
        algorithm = self.akurateco_hash_algorithm
        if not algorithm:
            _logger.warning(
                "No hash algorithm is set on the provider %s; %s is used.",
                self.id, const.DEFAULT_HASH_ALGORITHM,
            )
            algorithm = const.DEFAULT_HASH_ALGORITHM
        return akurateco_utils.calculate_hash(
            values, self.akurateco_password, algorithm, ascii_only=ascii_only
        )

    def _akurateco_make_request(self, endpoint, payload):
        """ Post a JSON request to the platform's checkout API and return its JSON response.

        Note: self.ensure_one()

        :param str endpoint: The API endpoint, e.g. `/api/v1/session`.
        :param dict payload: The request payload.
        :return: The JSON-formatted content of the response.
        :rtype: dict
        :raise OrderNotFoundError: If the platform has no payment of the requested order.
        :raise ValidationError: If no Checkout URL is set, the platform cannot be reached, refuses
                                the request or answers something other than a JSON object.
        """
        self.ensure_one()
        checkout_url = (self.akurateco_checkout_url or '').strip().rstrip('/')
        if not checkout_url:
            # A disabled provider may have no Checkout URL; a late notification still lands here.
            _logger.warning("No Checkout URL is set on the provider %s.", self.id)
            raise ValidationError(_("Could not establish the connection to the API."))
        url = checkout_url + endpoint
        try:
            # A redirect could lead to another host or to http://, where a status can be forged.
            response = requests.post(
                url, json=payload, timeout=const.API_TIMEOUT, allow_redirects=False
            )
        except requests.exceptions.RequestException:
            _logger.exception("Unable to reach endpoint at %s", url)
            raise ValidationError(_("Could not establish the connection to the API."))
        try:
            response_data = response.json()
        except ValueError:
            response_data = None
        if not 200 <= response.status_code < 300:  # response.ok accepts redirects
            _logger.warning(
                "The API refused the request at %s with the status %s:\n%s",
                url, response.status_code, pprint.pformat(response_data),
            )
            error_class = ValidationError
            if (
                isinstance(response_data, dict)
                and response_data.get('error_code') == const.ORDER_NOT_FOUND_ERROR_CODE
            ):
                error_class = akurateco_utils.OrderNotFoundError
            raise error_class(
                akurateco_utils.format_api_error(response_data)
                or _("The API answered with the HTTP status %s.", response.status_code)
            )
        if not isinstance(response_data, dict):
            _logger.warning("Received an invalid response from %s.", url)
            raise ValidationError(_("The API returned an invalid response."))
        return response_data
