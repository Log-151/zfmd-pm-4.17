from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_zfmd_customer = fields.Boolean(
        string="兆方美迪客户",
        compute="_compute_is_zfmd_customer",
        inverse="_inverse_is_zfmd_customer",
        store=True,
    )
    zfmd_customer_manual = fields.Boolean(string="手动标记为兆方美迪客户")
    customer_code = fields.Char(string="客户编码")
    customer_level_1 = fields.Char(string="一级客户")
    customer_level_2 = fields.Char(string="二级客户")
    customer_level_3 = fields.Char(string="三级客户")
    province_name = fields.Char(string="省（区）")
    group_name = fields.Char(string="集团")
    zfmd_site_ids = fields.One2many("zfmd.site", "partner_id", string="场站")
    zfmd_contract_ids = fields.One2many("zfmd.contract", "partner_id", string="合同")

    @api.depends("zfmd_customer_manual", "zfmd_contract_ids", "zfmd_contract_ids.is_deleted")
    def _compute_is_zfmd_customer(self):
        for partner in self:
            partner.is_zfmd_customer = bool(
                partner.zfmd_customer_manual
                or partner.zfmd_contract_ids.filtered(lambda contract: not contract.is_deleted)
            )

    def _inverse_is_zfmd_customer(self):
        for partner in self:
            partner.zfmd_customer_manual = partner.is_zfmd_customer

    @api.model
    def _customer_code_targets(self, name):
        name = (name or "").strip()
        if not name:
            return []
        partners = self.sudo().with_context(active_test=False).search([("name", "=", name)])
        return [
            partners,
            self.env["zfmd.contract"]
            .sudo()
            .with_context(include_deleted=False, active_test=True)
            .search([("partner_id", "in", partners.ids)]),
            self.env["zfmd.project.management"]
            .sudo()
            .with_context(include_deleted=False, active_test=True)
            .search([("customer_name", "=", name)]),
            self.env["zfmd.receivable.plan"]
            .sudo()
            .with_context(include_deleted=False, active_test=True)
            .search([("customer_name", "=", name)]),
            self.env["zfmd.payment.record"]
            .sudo()
            .with_context(include_deleted=False, active_test=True)
            .search([("payer_name", "=", name)]),
        ]

    @api.model
    def _find_zfmd_customer_code(self, name):
        candidates = [
            record for records in self._customer_code_targets(name) for record in records if record.customer_code
        ]
        if not candidates:
            return False
        latest = max(candidates, key=lambda record: (record.write_date or record.create_date, record.id))
        return latest.customer_code

    @api.model
    def _sync_zfmd_customer_code(self, name, code=None):
        code = (code or "").strip() or self._find_zfmd_customer_code(name)
        if not code:
            return
        for records in self._customer_code_targets(name):
            changed = records.filtered(lambda record: record.customer_code != code)
            if changed:
                vals = {"customer_code": code}
                if changed._name == "zfmd.contract":
                    vals["customer_code_manual"] = False
                changed.with_context(skip_customer_code_sync=True, skip_zfmd_sync=True, auto_customer_code=True).write(
                    vals
                )

    @api.model
    def _reconcile_zfmd_customer_codes(self):
        """升级时补齐已有台账，冲突编码沿用最近修改记录的取值规则。"""
        names = set()
        for model_name, name_field in (
            ("res.partner", "name"),
            ("zfmd.contract", "partner_id.name"),
            ("zfmd.project.management", "customer_name"),
            ("zfmd.receivable.plan", "customer_name"),
            ("zfmd.payment.record", "payer_name"),
        ):
            model = self.env[model_name].sudo().with_context(include_deleted=False, active_test=True)
            if model_name == "res.partner":
                model = model.with_context(active_test=False)
            records = model.search([("customer_code", "!=", False)])
            names.update(name for name in records.mapped(name_field) if name)
        for name in sorted(names):
            self._sync_zfmd_customer_code(name)
        return len(names)

    @api.onchange("name")
    def _onchange_zfmd_customer_name(self):
        for partner in self:
            partner.customer_code = self._find_zfmd_customer_code(partner.name)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get("skip_customer_code_sync"):
            for record, vals in zip(records, vals_list):
                self._sync_zfmd_customer_code(record.name, vals.get("customer_code"))
        return records

    def write(self, vals):
        if vals.get("name") and not vals.get("customer_code") and not self.env.context.get("skip_customer_code_sync"):
            code = self._find_zfmd_customer_code(vals["name"])
            if code:
                vals = {**vals, "customer_code": code}
        result = super().write(vals)
        if {"name", "customer_code"} & set(vals):
            if not self.env.context.get("skip_customer_code_sync"):
                for partner in self:
                    self._sync_zfmd_customer_code(partner.name, vals.get("customer_code"))
            if not self.env.context.get("skip_zfmd_sync"):
                self.env["zfmd.sync.engine"].sync_contracts(self.zfmd_contract_ids)
        return result
