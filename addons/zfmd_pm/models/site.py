from odoo.exceptions import ValidationError

from odoo import api, fields, models


class ZfmdSite(models.Model):
    _name = "zfmd.site"
    _description = "场站"
    _inherit = [
        "mail.thread",
        "mail.activity.mixin",
        "zfmd.soft.delete.mixin",
        "zfmd.entry.confirmation.mixin",
    ]
    _order = "name"

    name = fields.Char(string="场站名称", required=True, tracking=True)
    partner_id = fields.Many2one("res.partner", string="客户", tracking=True)
    province_name = fields.Char(string="省（区）", tracking=True)
    group_name = fields.Char(string="集团", tracking=True)
    customer_level_1 = fields.Char(string="一级公司")
    customer_level_2 = fields.Char(string="二级公司")
    customer_level_3 = fields.Char(string="三级公司")
    site_category = fields.Selection(
        [
            ("wind", "风电场"),
            ("solar", "光伏电站"),
        ],
        string="场站类别",
    )
    other_name = fields.Char(string="其他名称")
    capacity_text = fields.Char(string="场站容量")
    note = fields.Text(string="备注")
    contract_ids = fields.One2many("zfmd.contract", "site_id", string="合同")

    @api.model
    def _find_by_name_and_province(self, name, province, partner_id=None):
        if not name or not province:
            return self.browse()
        domain = ["|", ("name", "=", name.strip()), ("other_name", "=", name.strip())]
        if partner_id:
            domain.append(("partner_id", "=", partner_id))
        sites = self.search(domain)
        matches = sites.filtered(lambda site: site.province_name == province.strip())
        legacy_sites = sites.filtered(lambda site: not site.province_name)
        if legacy_sites:
            matches |= (
                self.env["zfmd.contract"]
                .search(
                    [
                        ("site_id", "in", legacy_sites.ids),
                        ("province_name", "=", province.strip()),
                        ("entry_state", "=", "confirmed"),
                    ]
                )
                .mapped("site_id")
            )
        return matches if len(matches) == 1 else self.browse()

    def _company_hierarchy_vals(self, province):
        self.ensure_one()
        if not province or (self.province_name and self.province_name != province):
            return {}
        reference = (
            self.env["zfmd.contract"].search(
                [("site_id", "=", self.id), ("province_name", "=", province), ("entry_state", "=", "confirmed")],
                order="archive_date desc, id desc",
                limit=1,
            )
            if self.id
            else self.env["zfmd.contract"]
        )
        return {
            name: self[name] or self.partner_id[name] or reference[name] or False
            for name in ("customer_level_1", "customer_level_2", "customer_level_3")
        }

    @api.onchange("name", "province_name", "partner_id")
    def _onchange_company_hierarchy(self):
        for record in self:
            reference = self._find_by_name_and_province(record.name, record.province_name, record.partner_id.id)
            for name in ("customer_level_1", "customer_level_2", "customer_level_3"):
                if not record[name]:
                    record[name] = (reference[name] if reference else False) or record.partner_id[name]

    @api.model
    def _normalize_site_category(self, value):
        text = str(value or "").strip()
        if not text:
            return False
        if text in {"wind", "solar"}:
            return text
        if "风电" in text:
            return "wind"
        if "光伏" in text:
            return "solar"
        return False

    @api.constrains("name", "partner_id", "is_deleted")
    def _check_duplicate_site_name_per_partner(self):
        for record in self:
            if not record.name or record.is_deleted:
                continue
            domain = [
                ("id", "!=", record.id),
                ("name", "=", record.name),
                ("partner_id", "=", record.partner_id.id or False),
                ("is_deleted", "=", False),
            ]
            if self.search_count(domain):
                raise ValidationError("同一客户下不能存在重复的场站名称。")

    def write(self, vals):
        previous_service_keys = {
            (record.name, contract.province_name)
            for record in self
            for contract in record.contract_ids
            if record.name and contract.province_name
        }
        vals = dict(vals)
        if "site_category" in vals:
            vals["site_category"] = self._normalize_site_category(vals.get("site_category"))
        result = super().write(vals)
        if {"name", "province_name", "group_name"} & set(vals) and not self.env.context.get("skip_zfmd_sync"):
            confirmed_sites = self.filtered(lambda record: record.entry_state == "confirmed")
            self.env["zfmd.sync.engine"].sync_contracts(
                confirmed_sites.contract_ids,
                previous_service_keys=previous_service_keys,
            )
        return result

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            partner = self.env["res.partner"].browse(vals.get("partner_id"))
            for name in ("customer_level_1", "customer_level_2", "customer_level_3"):
                if not vals.get(name):
                    vals[name] = partner[name] or False
            if "site_category" in vals:
                vals["site_category"] = self._normalize_site_category(vals.get("site_category"))
        return super().create(vals_list)
