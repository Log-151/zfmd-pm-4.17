import re

from odoo import api, fields, models


class ZfmdReceivablePlan(models.Model):
    _name = "zfmd.receivable.plan"
    _description = "应收计划"
    _inherit = [
        "mail.thread",
        "zfmd.customer.code.mixin",
        "zfmd.soft.delete.mixin",
        "zfmd.entry.confirmation.mixin",
    ]
    _order = "display_order asc, id asc"

    name = fields.Char(string="应收记录编号", required=True, copy=False, default="New")
    display_order = fields.Integer(string="序号", default=0, index=True)
    contract_id = fields.Many2one("zfmd.contract", string="关联合同", tracking=True, ondelete="set null")
    source_contract_no = fields.Char(string="来源合同号", tracking=True)
    display_contract_no = fields.Char(string="合同编号", compute="_compute_display_contract_no", store=True)
    contract_match_state = fields.Selection(
        [
            ("matched", "已匹配合同"),
            ("unmatched", "未匹配合同"),
            ("empty", "无合同号"),
        ],
        string="合同匹配状态",
        compute="_compute_contract_match_state",
        store=True,
        index=True,
    )

    sale_manager = fields.Char(string="销售经理")
    customer_name = fields.Char(string="客户名称")
    sale_contact = fields.Char(string="销售联系人")
    province_name = fields.Char(string="省区")
    group_name = fields.Char(string="集团")
    site_name = fields.Char(string="场站名称")
    product_line = fields.Char(string="产品线")
    project_content = fields.Text(string="合同项目内容")

    contract_amount = fields.Float(string="合同金额（元）")
    receivable_item_name = fields.Char(string="应收款项名称")
    is_summary_line = fields.Boolean(string="是否汇总行", compute="_compute_is_summary_line", store=True)
    receivable_amount = fields.Float(string="应收款项金额（元）")
    receivable_date = fields.Date(string="应收时间", tracking=True)
    receivable_date_text = fields.Char(string="应收时间说明")

    pending_progress_date = fields.Char(string="待工程实施进展确定回款时间")
    promised_entry_date = fields.Date(string="销售经理承诺进入回款期时间")
    promised_entry_date_text = fields.Char(string="进入回款期时间原值")
    promised_payment_date = fields.Date(string="销售经理承诺回款时间")
    promised_payment_date_text = fields.Char(string="承诺回款时间原值")
    promised_payment_amount = fields.Float(string="销售经理承诺回款金额（元）")

    actual_payment_date = fields.Date(string="实际回款时间")
    actual_payment_date_text = fields.Char(string="实际回款时间原值")
    actual_payment_amount = fields.Float(string="实际回款金额（元）")
    actual_payment_manual = fields.Boolean(string="手动维护实际回款")
    overdue_months = fields.Integer(string="超期时间（月）")

    actual_invoice_date = fields.Date(string="实际开票时间")
    actual_invoice_date_text = fields.Char(string="实际开票时间原值")
    actual_invoice_manual = fields.Boolean(string="手动维护实际开票时间")
    invoice_record_ids = fields.Many2many(
        "zfmd.invoice.record",
        "zfmd_invoice_receivable_plan_rel",
        "receivable_plan_id",
        "invoice_record_id",
        string="开票记录",
    )
    invoiced_amount = fields.Float(string="已开票金额（元）", compute="_compute_invoiced_amount")
    actual_arrival_date = fields.Date(string="实际到货时间")
    actual_arrival_date_text = fields.Char(string="实际到货时间原值")
    arrival_voucher = fields.Selection([("yes", "有"), ("no", "无")], string="到货单")
    actual_acceptance_date = fields.Date(string="实际验收时间")
    actual_acceptance_date_text = fields.Char(string="实际验收时间原值")
    acceptance_voucher = fields.Selection([("yes", "有"), ("no", "无")], string="验收单")

    late_payment_months = fields.Integer(
        string="迟后回款月数数值",
        compute="_compute_late_payment_months",
    )
    late_payment_months_display = fields.Char(string="迟后回款的月数", compute="_compute_late_payment_months")

    payment_term = fields.Text(string="合同约定付款条件")
    exception_type = fields.Selection(
        [
            ("none", "无"),
            ("bad_debt", "坏账"),
            ("deduction", "扣款"),
            ("cancel", "作废"),
            ("other", "其他异常"),
        ],
        string="异常类型",
        default="none",
        tracking=True,
    )
    exception_reason = fields.Char(string="异常说明")
    state = fields.Selection(
        [
            ("draft", "草稿"),
            ("pending", "未到期"),
            ("due", "已到期"),
            ("partial", "部分回款"),
            ("paid", "已回款"),
            ("bad", "坏账/扣款"),
        ],
        string="状态",
        compute="_compute_state",
        store=True,
        readonly=False,
        tracking=True,
    )
    payment_category = fields.Char(string="回款类别")
    bad_debt_info = fields.Text(string="坏账信息")
    bad_debt_amount = fields.Float(string="坏账金额（元）")
    note = fields.Text(string="备注")
    import_source_file = fields.Char(string="导入来源文件")
    import_source_hash = fields.Char(string="导入文件指纹", index=True)
    import_source_row = fields.Integer(string="导入来源行号")

    message_has_sms_error = fields.Boolean(groups="base.group_no_one")

    @api.depends("contract_id", "source_contract_no")
    def _compute_display_contract_no(self):
        for record in self:
            record.display_contract_no = record.contract_id.name or record.source_contract_no or False

    @api.depends("contract_id", "source_contract_no")
    def _compute_contract_match_state(self):
        for record in self:
            if record.contract_id:
                record.contract_match_state = "matched"
            elif record.source_contract_no:
                record.contract_match_state = "unmatched"
            else:
                record.contract_match_state = "empty"

    def _prepare_contract_sync_vals(self, contract):
        return {
            "source_contract_no": contract.name or False,
            "customer_name": contract.partner_id.name or False,
            "sale_manager": contract.sale_manager or False,
            "sale_contact": contract.sale_contact or False,
            "province_name": contract.province_name or False,
            "group_name": contract.group_name or False,
            "site_name": contract.site_id.name or False,
            "product_line": contract.product_line or False,
            "project_content": contract.project_content or False,
            "contract_amount": contract.amount_total or 0.0,
        }

    @api.onchange("customer_name")
    def _onchange_customer_name(self):
        self._onchange_customer_name_code()

    @api.onchange("contract_id")
    def _onchange_contract_id(self):
        for record in self:
            if record.contract_id:
                for key, value in record._prepare_contract_sync_vals(record.contract_id).items():
                    setattr(record, key, value)
                record._onchange_customer_name_code()

    @api.onchange("site_name")
    def _onchange_site_name(self):
        for record in self:
            if record.contract_id:
                record._onchange_contract_id()
                continue
            site_name = (record.site_name or "").strip()
            if not site_name:
                continue
            site = self.env["zfmd.site"].search(
                ["|", ("name", "=", site_name), ("other_name", "=", site_name)],
                limit=2,
            )
            if len(site) != 1:
                continue
            site = site[:1]
            record.province_name = site.province_name or record.province_name
            record.group_name = site.group_name or record.group_name
            if site.partner_id:
                record.customer_name = site.partner_id.name or record.customer_name
            reference = self.env["zfmd.contract"].search(
                [("site_id", "=", site.id)],
                order="archive_date desc, id desc",
                limit=1,
            )
            if reference:
                record.product_line = reference.product_line or record.product_line
                record.project_content = reference.project_content or record.project_content
                record.sale_manager = reference.sale_manager or record.sale_manager
                record.sale_contact = reference.sale_contact or record.sale_contact

    @api.depends(
        "payment_category",
        "receivable_date",
        "actual_payment_date",
        "actual_payment_amount",
    )
    def _compute_late_payment_months(self):
        today = fields.Date.today()
        for record in self:
            payment_category = (record.payment_category or "").strip()
            has_actual_payment = bool(record.actual_payment_date) or bool(record.actual_payment_amount)
            if payment_category != "未回款" or not record.receivable_date or has_actual_payment:
                record.late_payment_months = 0
                record.late_payment_months_display = False
                continue
            months = (today.year - record.receivable_date.year) * 12 + (today.month - record.receivable_date.month)
            if today.day < record.receivable_date.day:
                months -= 1
            months = max(months, 0)
            record.late_payment_months = months
            record.late_payment_months_display = str(months)

    @api.depends("receivable_item_name")
    def _compute_is_summary_line(self):
        for record in self:
            item_name = (record.receivable_item_name or "").replace(" ", "").replace("\u3000", "")
            record.is_summary_line = item_name in {"合计", "总计", "汇总", "小计"}

    @api.depends(
        "receivable_amount",
        "invoice_record_ids.invoice_date",
        "invoice_record_ids.state",
        "invoice_record_ids.entry_state",
        "invoice_record_ids.is_deleted",
    )
    def _compute_invoiced_amount(self):
        for record in self:
            has_full_invoice = any(
                invoice.invoice_date
                and invoice.state != "cancel"
                and invoice.entry_state == "confirmed"
                and not invoice.is_deleted
                for invoice in record.invoice_record_ids
            )
            record.invoiced_amount = record.receivable_amount if has_full_invoice else 0.0

    @api.depends(
        "receivable_date",
        "receivable_amount",
        "actual_payment_amount",
        "exception_type",
    )
    def _compute_state(self):
        today = fields.Date.today()
        for record in self:
            if record.exception_type and record.exception_type != "none":
                record.state = "bad"
            elif (
                record.actual_payment_amount
                and record.receivable_amount
                and record.actual_payment_amount >= record.receivable_amount
            ):
                record.state = "paid"
            elif record.actual_payment_amount and record.actual_payment_amount > 0:
                record.state = "partial"
            elif record.receivable_date and record.receivable_date < today:
                record.state = "due"
            elif record.receivable_date:
                record.state = "pending"
            else:
                record.state = "draft"

    @api.model
    def _normalize_milestone_contract_no(self, number):
        number = (number or "").strip()
        if re.fullmatch(r"\d{5}(?:-\d+)*", number):
            return self.env["zfmd.contract"]._normalize_contract_name(number)
        return number

    def _milestone_siblings(self):
        self.ensure_one()
        number = self._normalize_milestone_contract_no(self.contract_id.name or self.source_contract_no)
        if not number or self.is_deleted:
            return self.browse()
        contract_model = self.env["zfmd.contract"]
        aliases = {number}
        key = contract_model._extract_contract_key(number)
        if contract_model._normalize_contract_name(key) == number:
            aliases.add(key)
        return (
            self.sudo()
            .with_context(include_deleted=False)
            .search(
                [
                    "|",
                    ("contract_id.name", "=", number),
                    "&",
                    ("contract_id", "=", False),
                    ("source_contract_no", "in", list(aliases)),
                ]
            )
        )

    @api.onchange("contract_id", "source_contract_no")
    def _onchange_contract_milestones(self):
        for record in self:
            number = self._normalize_milestone_contract_no(record.contract_id.name or record.source_contract_no)
            origin_number = self._normalize_milestone_contract_no(
                record._origin.contract_id.name or record._origin.source_contract_no
            )
            if record._origin and number == origin_number:
                continue
            siblings = record._milestone_siblings()
            if record._origin:
                siblings -= record._origin
            for name in ("actual_arrival_date", "actual_acceptance_date"):
                dated = siblings.filtered(name).sorted(
                    key=lambda item: (item.write_date or item.create_date, item.id), reverse=True
                )
                record[name] = dated[0][name] if dated else False
                record[f"{name}_text"] = False

    def _sync_contract_milestones(self, vals_list, inherit_missing=False):
        if self.env.context.get("skip_milestone_sync"):
            return
        for record, vals in zip(self, vals_list):
            siblings = record._milestone_siblings()
            shared_vals = {}
            for name in ("actual_arrival_date", "actual_acceptance_date"):
                if vals.get(name):
                    shared_vals[name] = fields.Date.to_date(vals[name])
                elif inherit_missing or name in vals:
                    dated = (
                        (siblings - record)
                        .filtered(name)
                        .sorted(key=lambda item: (item.write_date or item.create_date, item.id), reverse=True)
                    )
                    if dated:
                        shared_vals[name] = dated[0][name]
                if name in shared_vals:
                    shared_vals[f"{name}_text"] = False
            changed = siblings.filtered(lambda item: any(item[name] != value for name, value in shared_vals.items()))
            if changed:
                changed.with_context(skip_milestone_sync=True, skip_zfmd_sync=True, auto_link_sync=True).write(
                    shared_vals
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("zfmd.receivable.plan") or "New"
            if vals.get("receivable_item_name"):
                vals["receivable_item_name"] = str(vals["receivable_item_name"]).strip()
            if vals.get("contract_id"):
                contract = self.env["zfmd.contract"].browse(vals["contract_id"])
                vals.update(self._prepare_contract_sync_vals(contract))
            vals["actual_payment_manual"] = bool(vals.get("actual_payment_date") or vals.get("actual_payment_amount"))
            vals["actual_invoice_manual"] = bool(vals.get("actual_invoice_date"))
        records = super().create(vals_list)
        records._sync_contract_milestones(vals_list, inherit_missing=True)
        if not self.env.context.get("skip_zfmd_sync"):
            self.env["zfmd.sync.engine"].refresh_from_receivables(
                self.env["zfmd.sync.engine"]._contract_numbers(records)
            )
        return records

    def write(self, vals):
        if {"contract_id", "source_contract_no"} & set(vals) and len(self) > 1:
            for record in self:
                record.write(vals)
            return True
        old_contract_numbers = self.env["zfmd.sync.engine"]._contract_numbers(self)
        vals = dict(vals)
        if not self.env.context.get("auto_link_sync"):
            if {"actual_payment_date", "actual_payment_amount"} & set(vals):
                vals["actual_payment_manual"] = True
            if "actual_invoice_date" in vals:
                vals["actual_invoice_manual"] = True
        if vals.get("receivable_item_name"):
            vals["receivable_item_name"] = str(vals["receivable_item_name"]).strip()
        if vals.get("contract_id"):
            contract = self.env["zfmd.contract"].browse(vals["contract_id"])
            vals.update(self._prepare_contract_sync_vals(contract))
        relink = bool({"contract_id", "source_contract_no"} & set(vals))
        if relink and self:
            contract = (
                self.env["zfmd.contract"].browse(vals.get("contract_id")) if "contract_id" in vals else self.contract_id
            )
            number = self._normalize_milestone_contract_no(
                contract.name or vals.get("source_contract_no", self.source_contract_no)
            )
            old_number = self._normalize_milestone_contract_no(self.contract_id.name or self.source_contract_no)
            if number != old_number:
                for name in ("actual_arrival_date", "actual_acceptance_date"):
                    vals.setdefault(name, False)
                    vals.setdefault(f"{name}_text", False)
        result = super().write(vals)
        restoring = vals.get("is_deleted") is False
        if restoring or {"actual_arrival_date", "actual_acceptance_date", "contract_id", "source_contract_no"} & set(
            vals
        ):
            self._sync_contract_milestones([vals] * len(self), inherit_missing=relink or restoring)
        if not self.env.context.get("skip_zfmd_sync"):
            contract_numbers = old_contract_numbers | self.env["zfmd.sync.engine"]._contract_numbers(self)
            self.env["zfmd.sync.engine"].refresh_from_receivables(contract_numbers)
        return result
