import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    count = env["res.partner"]._reconcile_zfmd_customer_codes()
    _logger.info("Reconciled existing customer codes for %s customer names", count)
