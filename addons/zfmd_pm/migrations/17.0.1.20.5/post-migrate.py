from odoo import SUPERUSER_ID, api, fields


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    cron = env.ref("zfmd_pm.ir_cron_zfmd_refresh_project_management")
    if cron.numbercall == 0:
        # A single-use schedule deactivates itself after the first run.
        cron.write({"active": True, "numbercall": -1, "nextcall": fields.Datetime.now()})
    elif cron.numbercall == 1:
        cron.write({"numbercall": -1})
