"""
两步向导：新建/编辑接诊日志
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QMessageBox, QDateEdit,
    QDialog, QStackedWidget, QDoubleSpinBox,
)
from PySide6.QtCore import Qt, QDate

import logging

from ...services.consultation_service import ConsultationService
from ...services.medicine_service import MedicineService
from ...config import ClinicConfig
from ..style_manager import UiStyleManager
from .edit_page_layouts import build_info_page, build_rx_page
from .edit_rx_groups import PrescriptionGroupWidget
from .guard_dialog import confirm_guard
from ...services.consultation_guard import (
    GuardAction, need_confirm, message_for, snapshot_from_log,
    is_guard_enabled,
)

logger = logging.getLogger(__name__)


class ConsultationEditDialog(QDialog):
    """两步向导：Step 1 患者信息 → Step 2 处方"""

    def __init__(self, parent=None, log_id: int = None, service: ConsultationService = None):
        super().__init__(parent)
        self.log_id = log_id
        self.service = service or ConsultationService()
        self.config = ClinicConfig()
        self.style_mgr = UiStyleManager()
        self._med_fee_manually_set = False
        self._guard_snapshot = None  # 编辑模式在 _load_data 末尾赋值
        self.setWindowTitle("编辑接诊日志" if log_id else "新建接诊日志")
        self.setMinimumSize(960, 585)
        self.resize(1080, 630)

        # ── 主布局 ──
        self.stacked = QStackedWidget()

        self.info_page = QWidget()
        build_info_page(self)
        self.stacked.addWidget(self.info_page)

        self.rx_page = QWidget()
        build_rx_page(self)
        self.stacked.addWidget(self.rx_page)

        layout = QVBoxLayout(self)
        layout.addWidget(self.stacked)

        # ── 导航按钮 ──
        self.nav_layout = QHBoxLayout()

        self.back_btn = QPushButton("← 返回上一步")
        self.back_btn.clicked.connect(self._go_back)
        self.back_btn.setVisible(False)

        self.print_btn = QPushButton("🖨 打印处方")
        self.print_btn.clicked.connect(self._print_rx)
        self.print_btn.setVisible(False)

        self.nav_layout.addWidget(self.back_btn)
        self.nav_layout.addWidget(self.print_btn)
        self.nav_layout.addStretch()

        self.next_btn = QPushButton("下一步 → 开处方")
        self.next_btn.clicked.connect(self._go_next)
        self.nav_layout.addWidget(self.next_btn)

        self.save_btn = QPushButton("💾 保存")
        self.save_btn.clicked.connect(self._save)
        self.save_btn.setVisible(False)

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.clicked.connect(self.reject)
        self.nav_layout.addWidget(self.cancel_btn)

        layout.addLayout(self.nav_layout)

        # 如果编辑已有记录，加载数据
        if log_id:
            self._load_data(log_id)

    # ── 组管理 ──────────────────────────────────────

    def _add_new_group(self, group_index: int = None):
        """新增一个用药方案组"""
        if group_index is None:
            group_index = len(self.group_widgets)
        group = PrescriptionGroupWidget(self._groups_container, group_index=group_index)
        group.data_changed.connect(self._update_total_ui)
        group.remove_requested.connect(self._remove_group)
        # 插入到 stretch 前面
        self._groups_layout.insertWidget(self._groups_layout.count() - 1, group)
        self.group_widgets.append(group)
        self._renumber_groups()
        group.usage_input.setFocus()
        self._update_total_ui()

    def _remove_group(self, group_widget):
        """删除指定的组"""
        self.group_widgets.remove(group_widget)
        self._groups_layout.removeWidget(group_widget)
        group_widget.deleteLater()
        self._renumber_groups()
        self._update_total_ui()

    def _renumber_groups(self):
        """重新编号所有组（删除/新增后保持序号连续）"""
        for i, gw in enumerate(self.group_widgets):
            gw.update_index(i)

    # ── 引用历史处方 ───────────────────────────────

    def _load_from_history(self):
        """从该患者的历史就诊记录加载处方"""
        name = self.patient_name.text().strip()
        if not name:
            QMessageBox.warning(self, "提示", "请先填写患者姓名")
            return

        phone = self.patient_phone.text().strip()
        history = self.service.get_patient_history(name, phone)
        if self.log_id:
            history = [h for h in history if h.id != self.log_id]
        if not history:
            QMessageBox.information(self, "提示", "未找到该患者的历史就诊记录")
            return

        from PySide6.QtWidgets import QInputDialog
        labels = []
        for h in history:
            groups_count = len(h.prescription_groups) if hasattr(h, 'prescription_groups') and h.prescription_groups else 1
            diag = (h.diagnosis or "")[:40]
            labels.append(f"{h.visit_date} | {diag} | {groups_count}组")

        item, ok = QInputDialog.getItem(
            self, "引用历史处方",
            f"患者 {name} 的历史记录（共 {len(history)} 次）:", labels, 0, False,
        )
        if not ok:
            return

        idx = labels.index(item)
        selected = history[idx]

        # 确认覆盖
        if self.group_widgets:
            reply = QMessageBox.question(
                self, "确认覆盖",
                "引用历史处方将替换当前所有组和药品明细，是否继续？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
            # 清除当前组
            for gw in list(self.group_widgets):
                self._remove_group(gw)

        # 加载历史处方
        if hasattr(selected, 'prescription_groups') and selected.prescription_groups:
            for pg in selected.prescription_groups:
                gw = PrescriptionGroupWidget(self._groups_container, group_index=pg.group_index or 0)
                gw.set_group_data(
                    usage_method=pg.usage_method or "",
                    frequency=pg.frequency or "",
                    duration=pg.duration or "",
                    notes=getattr(pg, "notes", "") or "",
                )
                gw.data_changed.connect(self._update_total_ui)
                gw.remove_requested.connect(self._remove_group)
                self._groups_layout.insertWidget(self._groups_layout.count() - 1, gw)
                self.group_widgets.append(gw)

                for item in pg.items:
                    gw._add_item_row_from_db(
                        medicine_name=item.medicine_name,
                        medicine_id=item.medicine_id,
                        dosage=item.dosage or "",
                        specification=item.specification or "",
                        quantity=item.quantity or 0,
                        unit_price=float(item.unit_price or 0),
                        notes=item.notes or "",
                    )
        elif selected.prescription_items:
            # 旧数据兼容
            gw = PrescriptionGroupWidget(self._groups_container, group_index=0)
            gw.data_changed.connect(self._update_total_ui)
            gw.remove_requested.connect(self._remove_group)
            self._groups_layout.insertWidget(self._groups_layout.count() - 1, gw)
            self.group_widgets.append(gw)
            for item in selected.prescription_items:
                gw._add_item_row_from_db(
                    medicine_name=item.medicine_name,
                    medicine_id=item.medicine_id,
                    dosage=item.dosage or "",
                    specification=item.specification or "",
                    quantity=item.quantity or 0,
                    unit_price=float(item.unit_price or 0),
                    notes=item.notes or "",
                )

        self._renumber_groups()
        self._update_total_ui()

    # ── 收费总计 ──────────────────────────────────

    def _update_total_ui(self):
        """汇总所有组的药品费，刷新收费显示"""
        med_total = 0.0
        if not self._med_fee_manually_set:
            med_total = self._calc_med_total()

        self.med_fee_input.blockSignals(True)
        self.med_fee_input.setValue(med_total)
        self.med_fee_input.blockSignals(False)

        fee = self.fee_input.value()
        med = self.med_fee_input.value()
        extra = self.extra_fee_input.value()
        total = fee + med + extra
        self.total_label.setText(f"{total:.2f} 元")

    def _calc_med_total(self) -> float:
        """遍历所有组，从表格内联单价计算药品费总额"""
        total = 0.0
        for gw in self.group_widgets:
            for item in gw.collect_items():
                qty = item.get("quantity", 0) or 0
                price = float(item.get("unit_price", 0) or 0)
                total += qty * price
        return total

    def _on_med_fee_changed(self):
        """标记药品费已被手动修改，不再自动覆盖"""
        self._med_fee_manually_set = True
        self._update_total_ui()

    # ── 年龄自动计算 ──────────────────────────────

    def _calc_age(self):
        """根据出生日期（年月）和就诊日期自动计算年龄"""
        birth_text = self.patient_birth.text().strip()
        if not birth_text:
            return

        parts = birth_text.split("-")
        try:
            birth_year = int(parts[0]) if parts[0].isdigit() else None
            birth_month = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        except (IndexError, ValueError):
            return

        if not birth_year or birth_year < 1900:
            return

        try:
            visit = self.visit_date.date()
        except Exception:
            visit = QDate.currentDate()

        years = visit.year() - birth_year
        if years < 0:
            self.patient_age.setText("")
            return

        if birth_month:
            months = visit.month() - birth_month
            if months < 0:
                years -= 1
                months += 12
            if years >= 1:
                self.patient_age.setText(f"{years}岁{months}月" if months else f"{years}岁")
            else:
                self.patient_age.setText(f"{months}月" if months else "新生儿")
        else:
            self.patient_age.setText(f"{years}岁")

    # ── 导航 ──────────────────────────────────────

    def _go_next(self):
        """Step 0 → Step 1：校验患者信息后跳转处方页"""
        name = self.patient_name.text().strip()
        if not name:
            QMessageBox.warning(self, "校验失败", "患者姓名不能为空")
            return

        summary = (
            f"患者: {name}"
            f" | {'性别: ' + self.patient_gender.text().strip() if self.patient_gender.text().strip() else ''}"
            f" | {self.patient_age.text().strip() if self.patient_age.text().strip() else ''}"
            f" | {self.patient_phone.text().strip() if self.patient_phone.text().strip() else ''}"
            f" | 诊断: {self.diagnosis.toPlainText().strip()[:40] if self.diagnosis.toPlainText().strip() else '待填写'}"
        )
        self.summary_label.setText(summary)

        self.stacked.setCurrentIndex(1)
        self.back_btn.setVisible(True)
        self.print_btn.setVisible(True)
        self.next_btn.setVisible(False)
        self.save_btn.setVisible(True)
        self._scroll_area.setFocus()

    def _go_back(self):
        """Step 1 → Step 0：返回编辑患者信息"""
        self.stacked.setCurrentIndex(0)
        self.back_btn.setVisible(False)
        self.print_btn.setVisible(False)
        self.next_btn.setVisible(True)
        self.save_btn.setVisible(False)

    # ── 向当前组添加药品 ──────────────────────────

    def _ensure_last_group(self) -> object:
        """确保至少有一个组，返回最后一个组"""
        if not self.group_widgets:
            self._add_new_group()
        return self.group_widgets[-1]

    def _add_medicine_to_rx(self, med):
        """从药品目录选择后加入当前组（兼容旧调用）"""
        group = self._ensure_last_group()
        from PySide6.QtWidgets import QInputDialog
        dosage, ok = QInputDialog.getText(
            self, "每次用量", f"请输入「{med.name}」每次用量（如 2片、1支）:",
        )
        if ok:
            dosage = dosage.strip()
            num = PrescriptionGroupWidget._extract_number(dosage)
            dosage_num = str(int(num)) if num == int(num) else str(num) if num else ""
            unit = PrescriptionGroupWidget._extract_unit(dosage) if dosage else ""
            group._add_item_row(med, dosage_num=dosage_num, unit=unit)

    def _pick_from_catalog(self):
        """从药品目录选择弹窗"""
        from ..medicine_widget import MedicinePickerDialog

        dialog = MedicinePickerDialog(parent=self)
        if dialog.exec() == QDialog.Accepted and dialog.selected_medicine:
            self._add_medicine_to_rx(dialog.selected_medicine)

    def _add_new_medicine(self):
        """新增药品到目录，然后自动填入处方"""
        from ..medicine_widget import MedicineEditDialog

        dialog = MedicineEditDialog(parent=self)
        if dialog.exec() == QDialog.Accepted and dialog._saved_medicine:
            self._add_medicine_to_rx(dialog._saved_medicine)

    # ── 打印处方 ──────────────────────────────────

    def _print_rx(self):
        """处方页面直接打印（先保存到数据库，再打印）"""
        self._save(silent=True)

    # ── 保存 ──────────────────────────────────────

    # ── 保存拆分子方法 ──────────────────────────────

    def _validate_and_get_name(self) -> str | None:
        """校验患者姓名，为空则弹窗提示并返回 None"""
        name = self.patient_name.text().strip()
        if not name:
            QMessageBox.warning(self, "校验失败", "患者姓名不能为空")
            return None
        return name

    def _collect_groups_data(self) -> list[dict]:
        """从所有组控件收集数据（数据已由表格内联提供，无需额外查询）"""
        groups = []
        for gw in self.group_widgets:
            g = gw.get_group_data()
            g["items"] = gw.collect_items()
            groups.append(g)
        return groups

    @staticmethod
    def _build_western_med_raw_from_groups(groups: list[dict]) -> str:
        """从所有组提取药品名，拼接为西/成药字符串"""
        names = []
        for g in groups:
            for item in g.get("items", []):
                if item.get("medicine_name"):
                    names.append(item["medicine_name"])
        return ", ".join(names)

    def _collect_form_data(self):
        """收集表单字段值（不含金额/处方，这些由调用方单独传入）"""
        return {
            "patient_name": self.patient_name.text().strip(),
            "patient_gender": self.patient_gender.text().strip(),
            "patient_age": self.patient_age.text().strip(),
            "patient_birth": self.patient_birth.text().strip(),
            "patient_phone": self.patient_phone.text().strip(),
            "patient_id_number": self.patient_id_number.text().strip(),
            "patient_address": self.patient_address.text().strip(),
            "patient_allergy": self.patient_allergy.text().strip(),
            "visit_date": self.visit_date.date().toPython(),
            "visit_type": self.visit_type.text().strip(),
            "doctor_name": self.doctor_name.text().strip(),
            "chief_complaint": self.chief_complaint.toPlainText().strip(),
            "diagnosis": self.diagnosis.toPlainText().strip(),
            "exam_items": self.exam_items.toPlainText().strip(),
            "treatment_items": self.treatment_items.toPlainText().strip(),
            "doctor_notes": self.doctor_notes.toPlainText().strip(),
        }

    def _check_guard(self) -> bool:
        """历史病历守卫检查，返回 False 表示用户取消操作"""
        if self.log_id and need_confirm(
            GuardAction.SAVE, self._guard_snapshot, enabled=is_guard_enabled(),
        ):
            title, body = message_for(GuardAction.SAVE, self._guard_snapshot)
            if not confirm_guard(self, title, body, yes_text="确认保存", no_text="取消"):
                return False
        return True

    def _update_existing(self, form_data: dict, groups: list[dict],
                         western_medicine_raw: str, consultation_fee: float,
                         extra_fee: float, total_amount: float):
        """更新已有接诊日志"""
        self.service.update(
            self.log_id,
            western_medicine_raw=western_medicine_raw,
            consultation_fee=consultation_fee,
            extra_fee=extra_fee,
            total_amount=total_amount,
            **form_data,
        )
        self.service.update_groups(self.log_id, groups)

    def _create_new(self, form_data: dict, groups: list[dict],
                    western_medicine_raw: str, consultation_fee: float,
                    extra_fee: float, total_amount: float):
        """新建接诊日志"""
        log = self.service.create(
            western_medicine_raw=western_medicine_raw,
            consultation_fee=consultation_fee,
            extra_fee=extra_fee,
            total_amount=total_amount,
            groups=groups,
            **form_data,
        )
        self.log_id = log.id

        # 仅在创建时累计使用次数，编辑/打印不重复加
        med_ids = []
        for g in groups:
            for item in g.get("items", []):
                if item.get("medicine_id"):
                    med_ids.append(item["medicine_id"])
        if med_ids:
            MedicineService().bulk_increment_usage(med_ids)

    def _show_preview_after_save(self):
        """保存后打开打印预览（silent 模式）"""
        from ...printing.preview_dialog import PrescriptionPreviewDialog
        log = self.service.get_by_id(self.log_id)
        if log:
            dialog = PrescriptionPreviewDialog(log, self)
            dialog.exec()

    # ── 保存主方法 ──────────────────────────────

    def _save(self, silent=False):
        """保存接诊日志（编排方法，调用拆分子方法）"""
        name = self._validate_and_get_name()
        if name is None:
            return

        # 确保至少有一组
        if not self.group_widgets:
            self._add_new_group()

        groups = self._collect_groups_data()
        western_medicine_raw = self._build_western_med_raw_from_groups(groups)

        consultation_fee = self.fee_input.value()
        extra_fee = self.extra_fee_input.value()
        total_amount = consultation_fee + self.med_fee_input.value() + extra_fee

        self.config.set("consultation_fee", consultation_fee)

        if not self._check_guard():
            return

        form_data = self._collect_form_data()

        try:
            if self.log_id:
                self._update_existing(
                    form_data, groups, western_medicine_raw,
                    consultation_fee, extra_fee, total_amount,
                )
            else:
                self._create_new(
                    form_data, groups, western_medicine_raw,
                    consultation_fee, extra_fee, total_amount,
                )

            if silent:
                self._show_preview_after_save()
                # 预览关闭后自动关闭对话框，这样父窗口的 Accepted 信号
                # 会触发 _load_data()，列表自动刷新
                self.accept()
                return

            self.accept()
        except Exception as e:
            logger.exception("保存接诊日志失败")
            QMessageBox.warning(self, "保存失败", str(e))

    # ── 加载已有数据 ──────────────────────────────

    def _load_data(self, log_id: int):
        """编辑模式 — 加载已有数据"""
        log = self.service.get_by_id(log_id)
        if not log:
            return

        self.patient_name.setText(log.patient_name)
        self.patient_gender.setText(log.patient_gender or "")
        self.patient_age.setText(log.patient_age or "")
        self.patient_phone.setText(log.patient_phone or "")
        self.patient_id_number.setText(log.patient_id_number or "")
        self.patient_address.setText(log.patient_address or "")
        self.patient_allergy.setText(log.patient_allergy or "")
        if log.patient_birth:
            self.patient_birth.setText(log.patient_birth)

        if log.visit_date:
            self.visit_date.setDate(QDate(log.visit_date.year, log.visit_date.month, log.visit_date.day))
        else:
            self.visit_date.setDate(QDate.currentDate())
        self.visit_type.setText(log.visit_type or "")
        self.doctor_name.setText(log.doctor_name or "")
        self.chief_complaint.setText(log.chief_complaint or "")
        self.diagnosis.setText(log.diagnosis or "")
        self.exam_items.setText(log.exam_items or "")
        self.treatment_items.setText(log.treatment_items or "")
        self.doctor_notes.setText(log.doctor_notes or "")

        if log.consultation_fee is not None:
            self.fee_input.setValue(float(log.consultation_fee))
        if log.extra_fee is not None:
            self.extra_fee_input.setValue(float(log.extra_fee))

        # 加载用药方案组
        if log.prescription_groups:
            for pg in log.prescription_groups:
                gw = PrescriptionGroupWidget(self._groups_container, group_index=pg.group_index or 0)
                gw.set_group_data(
                    usage_method=pg.usage_method or "",
                    frequency=pg.frequency or "",
                    duration=pg.duration or "",
                    notes=getattr(pg, "notes", "") or "",
                )
                gw.data_changed.connect(self._update_total_ui)
                gw.remove_requested.connect(self._remove_group)
                self._groups_layout.insertWidget(self._groups_layout.count() - 1, gw)
                self.group_widgets.append(gw)

                for item in pg.items:
                    gw._add_item_row_from_db(
                        medicine_name=item.medicine_name,
                        medicine_id=item.medicine_id,
                        dosage=item.dosage or "",
                        specification=item.specification or "",
                        quantity=item.quantity or 0,
                        unit_price=float(item.unit_price or 0),
                        notes=item.notes or "",
                    )
            self._renumber_groups()
        elif log.prescription_items:
            # 旧数据兼容：没有组但有明细，创建一个默认组
            gw = PrescriptionGroupWidget(self._groups_container, group_index=0)
            gw.data_changed.connect(self._update_total_ui)
            gw.remove_requested.connect(self._remove_group)
            self._groups_layout.insertWidget(self._groups_layout.count() - 1, gw)
            self.group_widgets.append(gw)
            for item in log.prescription_items:
                gw._add_item_row_from_db(
                    medicine_name=item.medicine_name,
                    medicine_id=item.medicine_id,
                    dosage=item.dosage or "",
                    specification=item.specification or "",
                    quantity=item.quantity or 0,
                    unit_price=float(item.unit_price or 0),
                    notes=item.notes or "",
                )

        self._update_total_ui()

        # 缓存快照供守卫使用
        self._guard_snapshot = snapshot_from_log(log)

        if log_id:
            self._go_next()

    @staticmethod
    def _int_or_none(value: str) -> int | None:
        try:
            return int(value) if value else None
        except ValueError:
            return None
