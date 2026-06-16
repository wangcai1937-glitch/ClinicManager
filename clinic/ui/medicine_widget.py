"""
药品目录管理页面 — 药品的增删改查、导入导出、选择器
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QPushButton, QLineEdit, QLabel, QMessageBox,
    QDialog, QFormLayout, QFileDialog, QProgressDialog, QApplication,
)
from PySide6.QtCore import Qt, Signal, Slot

from .column_constants import (COL_MED_ID, COL_MED_NAME, COL_MED_SPEC,
    COL_MED_DOSAGE_FORM, COL_MED_CATEGORY, COL_MED_SUB_CATEGORY, COL_MED_MANUFACTURER,
    COL_MED_UNIT, COL_MED_PURCHASE_PRICE, COL_MED_PRICE, COL_MED_UNIT_RETAIL,
    COL_MED_PRICE_RETAIL, COL_MED_APPROVAL, COL_MED_BARCODE, COL_MED_INSURANCE_CODE,
    COL_MED_GENERIC_NAME, COL_MED_INSURANCE_CAT, COL_MED_PRICE_LIMIT,
    COL_MED_PRESCRIPTION_NAME, COL_PICKER_ID, COL_PICKER_NAME, COL_PICKER_SPEC,
    COL_PICKER_MANUFACTURER, COL_PICKER_UNIT, COL_PICKER_PRICE)
from ..services.medicine_service import MedicineService
from ..io_module.medicine_importer import MedicineImportEngine
from .style_manager import UiStyleManager, TableZoomFilter, TABLE_MEDICINE, TABLE_MED_PICKER


class MedicineWidget(QWidget):
    """药品目录管理页面"""

    def __init__(self, service: MedicineService = None, parent=None):
        super().__init__(parent)
        self.service = service or MedicineService()
        self.style_mgr = UiStyleManager()
        self._setup_ui()
        self._load_data()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # 搜索栏
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索药品名称...")
        self.search_input.returnPressed.connect(self._search)

        search_btn = QPushButton("🔍 查询")
        search_btn.clicked.connect(self._search)

        reset_btn = QPushButton("🔄 全部")
        reset_btn.clicked.connect(self._load_data)

        search_layout.addWidget(QLabel("药品名:"))
        search_layout.addWidget(self.search_input, 1)
        search_layout.addWidget(search_btn)
        search_layout.addWidget(reset_btn)
        layout.addLayout(search_layout)

        # 操作按钮
        btn_layout = QHBoxLayout()

        self.new_btn = QPushButton("➕ 新增药品")
        self.new_btn.clicked.connect(self._new_medicine)
        btn_layout.addWidget(self.new_btn)

        self.edit_btn = QPushButton("✏ 编辑")
        self.edit_btn.clicked.connect(self._edit_medicine)
        btn_layout.addWidget(self.edit_btn)

        self.delete_btn = QPushButton("🗑 删除")
        self.delete_btn.clicked.connect(self._delete_medicine)
        btn_layout.addWidget(self.delete_btn)

        btn_layout.addStretch()

        self.import_btn = QPushButton("📥 导入")
        self.import_btn.clicked.connect(self._import_medicines)
        btn_layout.addWidget(self.import_btn)

        self.export_btn = QPushButton("📤 导出")
        self.export_btn.clicked.connect(self._export_medicines)
        btn_layout.addWidget(self.export_btn)

        layout.addLayout(btn_layout)

        # 数据表格
        self.table = QTableWidget()
        self.table.setColumnCount(28)
        self.table.setHorizontalHeaderLabels([
            "药品编号", "药品名称", "药品规格", "药品剂型", "药品分类", "所属类别",
            "厂家/产地", "售卖单位", "进货单价", "售卖单价",
            "拆零单位", "拆零售价", "批准文号", "基药分类", "条码",
            "国家医保编码", "国家医保名称", "医保分类", "限制用药说明", "限价",
            "拼音简码", "五笔简码", "通用药名", "处方名称", "药监编码",
            "独立支付药品", "独立支付标准", "溯源标识码"
        ])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.doubleClicked.connect(self._edit_medicine)

        # 使用 UiStyleManager 统一配置行高和列宽
        col_widths = {0: 80, 1: 160, 2: 140, 3: 70, 4: 80, 5: 120,
                      6: 120, 7: 70, 8: 80, 9: 80}
        self.style_mgr.setup_table(self.table, TABLE_MEDICINE, col_widths, reorderable=True)

        # 隐藏无对应模型字段的列（保留列索引以备扩展）
        _NO_FIELD_COLS = (13, 18, 20, 21, 22, 24, 25, 26, 27)
        for col in _NO_FIELD_COLS:
            self.table.setColumnHidden(col, True)

        # Ctrl+滚轮缩放
        self._med_zoom = TableZoomFilter(self.table)
        self.table.viewport().installEventFilter(self._med_zoom)

        layout.addWidget(self.table)

        # 统计
        self.status_label = QLabel("")
        layout.addWidget(self.status_label)

    def _load_data(self):
        records = self.service.get_all()
        self._populate_table(records)

    def _populate_table(self, records):
        # 隐藏列的索引 — 这些列不显示，无需填充数据
        _HIDDEN_COLS = {13, 18, 20, 21, 22, 24, 25, 26, 27}

        self.table.setRowCount(len(records))
        for i, med in enumerate(records):
            self.table.setItem(i, COL_MED_ID, QTableWidgetItem(str(med.id)))
            self.table.setItem(i, COL_MED_NAME, QTableWidgetItem(med.name or ""))
            self.table.setItem(i, COL_MED_SPEC, QTableWidgetItem(med.specification or ""))
            self.table.setItem(i, COL_MED_DOSAGE_FORM, QTableWidgetItem(med.dosage_form or ""))
            self.table.setItem(i, COL_MED_CATEGORY, QTableWidgetItem(med.category or ""))
            self.table.setItem(i, COL_MED_SUB_CATEGORY, QTableWidgetItem(med.sub_category or ""))
            self.table.setItem(i, COL_MED_MANUFACTURER, QTableWidgetItem(med.manufacturer or ""))
            self.table.setItem(i, COL_MED_UNIT, QTableWidgetItem(med.unit or ""))
            self.table.setItem(i, COL_MED_PURCHASE_PRICE, QTableWidgetItem(
                f"{med.purchase_price:.2f}" if med.purchase_price else "0.00"
            ))
            self.table.setItem(i, COL_MED_PRICE, QTableWidgetItem(
                f"{med.price:.2f}" if med.price else "0.00"
            ))
            self.table.setItem(i, COL_MED_UNIT_RETAIL, QTableWidgetItem(med.unit_retail or ""))
            self.table.setItem(i, COL_MED_PRICE_RETAIL, QTableWidgetItem(
                f"{med.price_retail:.2f}" if med.price_retail else "0.00"
            ))
            self.table.setItem(i, COL_MED_APPROVAL, QTableWidgetItem(med.approval_number or ""))
            # 13 = 基药分类（隐藏）
            self.table.setItem(i, COL_MED_BARCODE, QTableWidgetItem(med.barcode or ""))
            self.table.setItem(i, COL_MED_INSURANCE_CODE, QTableWidgetItem(med.insurance_code or ""))
            self.table.setItem(i, COL_MED_GENERIC_NAME, QTableWidgetItem(med.generic_name or ""))
            self.table.setItem(i, COL_MED_INSURANCE_CAT, QTableWidgetItem(med.insurance_category or ""))
            # 18 = 限制用药说明（隐藏）
            self.table.setItem(i, COL_MED_PRICE_LIMIT, QTableWidgetItem(
                f"{med.price_limit:.2f}" if med.price_limit else "0.00"
            ))
            # 20-22 = 拼音简码/五笔简码/通用药名（隐藏）
            self.table.setItem(i, COL_MED_PRESCRIPTION_NAME, QTableWidgetItem(med.prescription_name or ""))
            # 24-27 = 无对应字段（隐藏）

        self.status_label.setText(f"共 {len(records)} 种药品")

    def _get_selected_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "提示", "请先选择一种药品")
            return None
        return int(self.table.item(row, 0).text())

    def _search(self):
        keyword = self.search_input.text().strip()
        records = self.service.search(keyword)
        self._populate_table(records)

    def _new_medicine(self):
        dialog = MedicineEditDialog(self)
        if dialog.exec() == QDialog.Accepted:
            self._load_data()

    def _edit_medicine(self):
        med_id = self._get_selected_id()
        if med_id is None:
            return
        dialog = MedicineEditDialog(self, med_id)
        if dialog.exec() == QDialog.Accepted:
            self._load_data()

    def _delete_medicine(self):
        med_id = self._get_selected_id()
        if med_id is None:
            return
        reply = QMessageBox.question(
            self, "确认删除",
            "确定要删除此药品吗？\n（已使用的处方记录不受影响）",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.service.delete(med_id)
            self._load_data()

    def _import_medicines(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "选择导入文件", "",
            "支持格式 (*.csv *.xlsx *.xls);;CSV (*.csv);;Excel 2007+ (*.xlsx);;Excel 97-2003 (*.xls)"
        )
        if not filepath:
            return

        try:
            engine = MedicineImportEngine()
            raw_records = engine.parse_file(filepath)
            records = engine.normalize(raw_records)

            if not records:
                QMessageBox.information(self, "提示", "文件中没有有效的药品数据")
                return

            progress = QProgressDialog("正在导入药品...", "取消", 0, len(records), self)
            progress.setWindowTitle("导入进度")
            progress.setWindowModality(Qt.WindowModal)

            def on_progress(current, total):
                progress.setValue(current)
                QApplication.processEvents()
                if progress.wasCanceled():
                    return False
                return True

            result = self.service.bulk_import(records, on_progress=on_progress)
            progress.close()

            msg = f"✅ 导入完成\n新增 {result['created']} 种，更新 {result['updated']} 种"
            if result['skipped']:
                msg += f"\n跳过 {result['skipped']} 条（无药品名称）"
            QMessageBox.information(self, "导入完成", msg)
            self._load_data()
        except Exception as e:
            QMessageBox.warning(self, "导入失败", str(e))

    def _export_medicines(self):
        records = self.service.get_all()
        if not records:
            QMessageBox.information(self, "提示", "没有数据可导出")
            return

        filepath, _ = QFileDialog.getSaveFileName(
            self, "导出药品目录", "药品目录.csv", "CSV 文件 (*.csv)"
        )
        if filepath:
            try:
                engine = MedicineImportEngine()
                engine.export(records, filepath)
                QMessageBox.information(self, "导出成功", f"已导出 {len(records)} 种药品")
            except Exception as e:
                QMessageBox.warning(self, "导出失败", str(e))


# ═══════════════════════════════════════════════════════
# 药品编辑对话框
# ═══════════════════════════════════════════════════════

class MedicineEditDialog(QDialog):
    """新增/编辑药品"""

    def __init__(self, parent=None, med_id: int = None):
        super().__init__(parent)
        self.med_id = med_id
        self.service = MedicineService()
        self._saved_medicine = None  # 保存成功后存这里，供调用方读取
        self.setWindowTitle("编辑药品" if med_id else "新增药品")
        self.setMinimumWidth(400)

        self._setup_ui()
        if med_id:
            self._load_data(med_id)

    def _setup_ui(self):
        form = QFormLayout(self)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("必填")
        form.addRow("药品名称 *:", self.name_input)

        self.spec_input = QLineEdit()
        self.spec_input.setPlaceholderText("如 0.25g×12片/盒")
        form.addRow("药品规格:", self.spec_input)

        self.dosage_form_input = QLineEdit()
        self.dosage_form_input.setPlaceholderText("如 片剂/胶囊/注射液")
        form.addRow("药品剂型:", self.dosage_form_input)

        self.manufacturer_input = QLineEdit()
        self.manufacturer_input.setPlaceholderText("生产厂家或产地")
        form.addRow("厂家/产地:", self.manufacturer_input)

        self.unit_input = QLineEdit()
        self.unit_input.setPlaceholderText("如 盒/瓶/支")
        form.addRow("售卖单位:", self.unit_input)

        self.price_input = QLineEdit()
        self.price_input.setPlaceholderText("如 12.50")
        form.addRow("售卖单价:", self.price_input)

        self.cat_input = QLineEdit()
        self.cat_input.setPlaceholderText("如 抗生素/降压药/中成药")
        form.addRow("药品分类:", self.cat_input)

        self.sub_category_input = QLineEdit()
        self.sub_category_input.setPlaceholderText("所属细分类别")
        form.addRow("所属类别:", self.sub_category_input)

        self.generic_name_input = QLineEdit()
        self.generic_name_input.setPlaceholderText("通用名称/医保名称")
        form.addRow("通用名称:", self.generic_name_input)

        self.purchase_price_input = QLineEdit()
        self.purchase_price_input.setPlaceholderText("如 8.00")
        form.addRow("进货单价:", self.purchase_price_input)

        self.approval_number_input = QLineEdit()
        self.approval_number_input.setPlaceholderText("国药准字...")
        form.addRow("批准文号:", self.approval_number_input)

        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("69开头条码")
        form.addRow("条码:", self.barcode_input)

        self.insurance_code_input = QLineEdit()
        self.insurance_code_input.setPlaceholderText("国家医保编码")
        form.addRow("国家医保编码:", self.insurance_code_input)

        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        save_btn = QPushButton("💾 保存")
        save_btn.clicked.connect(self._save)
        btn_layout.addWidget(save_btn)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        form.addRow(btn_layout)

    def _load_data(self, med_id):
        med = self.service.get_by_id(med_id)
        if med:
            self.name_input.setText(med.name)
            self.spec_input.setText(med.specification or "")
            self.dosage_form_input.setText(med.dosage_form or "")
            self.manufacturer_input.setText(med.manufacturer or "")
            self.unit_input.setText(med.unit or "")
            self.price_input.setText(f"{med.price:.2f}" if med.price else "0.00")
            self.cat_input.setText(med.category or "")
            self.sub_category_input.setText(med.sub_category or "")
            self.generic_name_input.setText(med.generic_name or "")
            self.purchase_price_input.setText(
                f"{med.purchase_price:.2f}" if med.purchase_price else "0.00"
            )
            self.approval_number_input.setText(med.approval_number or "")
            self.barcode_input.setText(med.barcode or "")
            self.insurance_code_input.setText(med.insurance_code or "")

    def _save(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "校验失败", "药品名称不能为空")
            return

        try:
            price = 0.0
            price_text = self.price_input.text().strip()
            if price_text:
                try:
                    price = float(price_text)
                except ValueError:
                    QMessageBox.warning(self, "输入无效", f"售卖单价「{price_text}」不是有效的数字，已按 0.00 处理")
                    price = 0.0

            purchase_price = 0.0
            purchase_price_text = self.purchase_price_input.text().strip()
            if purchase_price_text:
                try:
                    purchase_price = float(purchase_price_text)
                except ValueError:
                    QMessageBox.warning(self, "输入无效", f"进货单价「{purchase_price_text}」不是有效的数字，已按 0.00 处理")
                    purchase_price = 0.0

            kwargs = dict(
                name=name,
                specification=self.spec_input.text().strip(),
                unit=self.unit_input.text().strip(),
                manufacturer=self.manufacturer_input.text().strip(),
                category=self.cat_input.text().strip(),
                price=price,
                dosage_form=self.dosage_form_input.text().strip(),
                sub_category=self.sub_category_input.text().strip(),
                purchase_price=purchase_price,
                approval_number=self.approval_number_input.text().strip(),
                barcode=self.barcode_input.text().strip(),
                insurance_code=self.insurance_code_input.text().strip(),
                generic_name=self.generic_name_input.text().strip(),
            )

            if self.med_id:
                self.service.update(self.med_id, **kwargs)
                self._saved_medicine = self.service.get_by_id(self.med_id)
            else:
                self._saved_medicine = self.service.create(**kwargs)
            self.accept()
        except Exception as e:
            QMessageBox.warning(self, "保存失败", str(e))


# ═══════════════════════════════════════════════════════
# 药品选择器（在处方编辑中调用）
# ═══════════════════════════════════════════════════════

class MedicinePickerDialog(QDialog):
    """选择药品的弹窗，用于处方编辑时从药品目录选取"""

    selected_medicine = None

    def __init__(self, service: MedicineService = None, parent=None):
        super().__init__(parent)
        self.service = service or MedicineService()
        self.style_mgr = UiStyleManager()
        self.setWindowTitle("选择药品")
        self.setMinimumSize(500, 400)

        self._setup_ui()
        self._load_data()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # 搜索
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索...")
        self.search_input.textChanged.connect(self._search)
        search_layout.addWidget(self.search_input)
        layout.addLayout(search_layout)

        # 表格
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["ID", "药品名称", "规格", "厂家/产地", "单位", "单价(元)"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setColumnHidden(COL_PICKER_ID, True)
        self.style_mgr.setup_table(self.table, TABLE_MED_PICKER)
        self.table.doubleClicked.connect(self._select)
        layout.addWidget(self.table, 1)

        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        select_btn = QPushButton("✅ 选择")
        select_btn.clicked.connect(self._select)
        btn_layout.addWidget(select_btn)

        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)

    def _load_data(self, keyword=""):
        records = self.service.search(keyword)
        self.table.setRowCount(len(records))
        for i, med in enumerate(records):
            self.table.setItem(i, COL_PICKER_ID, QTableWidgetItem(str(med.id)))
            self.table.setItem(i, COL_PICKER_NAME, QTableWidgetItem(med.name))
            self.table.setItem(i, COL_PICKER_SPEC, QTableWidgetItem(med.specification or ""))
            self.table.setItem(i, COL_PICKER_MANUFACTURER, QTableWidgetItem(med.manufacturer or ""))
            self.table.setItem(i, COL_PICKER_UNIT, QTableWidgetItem(med.unit or ""))
            price_str = f"{med.price:.2f}" if med.price else "0.00"
            self.table.setItem(i, COL_PICKER_PRICE, QTableWidgetItem(price_str))
        self.table.resizeColumnsToContents()

    def _search(self):
        self._load_data(self.search_input.text().strip())

    def _select(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "提示", "请先选择一种药品")
            return

        med_id = int(self.table.item(row, 0).text())
        self.selected_medicine = self.service.get_by_id(med_id)
        self.accept()
