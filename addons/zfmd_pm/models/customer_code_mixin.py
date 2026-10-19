from odoo import api, fields, models


class ZfmdCustomerCodeMixin(models.AbstractModel):
    _name = "zfmd.customer.code.mixin"
    _description = "ZFMD 同名客户编码联动"

    customer_code = fields.Char(string="客户编码")
    _customer_name_field = "customer_name"

    def _onchange_customer_name_code(self):
        for record in self:
            record.customer_code = self.env["res.partner"]._find_zfmd_customer_code(record[record._customer_name_field])

    def _sync_customer_codes(self, vals_list):
        if self.env.context.get("skip_customer_code_sync"):
            return
        for record, vals in zip(self, vals_list):
            if record.is_deleted or ("active" in record._fields and not record.active):
                continue
            self.env["res.partner"]._sync_zfmd_customer_code(
                record[record._customer_name_field], vals.get("customer_code")
            )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_customer_codes(vals_list)
        return records

    def write(self, vals):
        restoring = vals.get("active") or vals.get("is_deleted") is False
        if restoring and not self.env.context.get("skip_customer_code_sync"):
            if len(self) > 1:
                for record in self:
                    record.write(vals)
                return True
            code = self.env["res.partner"]._find_zfmd_customer_code(self[self._customer_name_field])
            if code and not vals.get("customer_code"):
                vals = {**vals, "customer_code": code}
        name = vals.get(self._customer_name_field)
        if name and not vals.get("customer_code") and not self.env.context.get("skip_customer_code_sync"):
            code = self.env["res.partner"]._find_zfmd_customer_code(name)
            if code:
                vals = {**vals, "customer_code": code}
        result = super().write(vals)
        if {self._customer_name_field, "customer_code"} & set(vals):
            self._sync_customer_codes([vals] * len(self))
        return result
