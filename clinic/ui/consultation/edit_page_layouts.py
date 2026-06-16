"""
编辑对话框的页面布局构建函数（Step 0 患者信息 + Step 1 处方）
"""

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QGridLayout,
    QTableWidget, QTableWidgetItem,
    QPushButton, QLineEdit, QLabel, QDateEdit,
    QGroupBox, QTextEdit, QDoubleSpinBox, QScrollArea, QWidget, QFrame,
)
from PySide6.QtCore import Qt, QDate

from ..style_manager import TABLE_RX_EDIT


def build_info_page(dlg):
    """在 dlg.info_page 上构建患者信息 + 就诊信息布局"""
    layout = QVBoxLayout(dlg.info_page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)

    # ══════════════════════════════════════════════
    # 患者信息 (QGridLayout)
    # 8 列 = L1|F1 | L2|F2 | L3|F3 | L4|F4
    # ══════════════════════════════════════════════
    p_group = QGroupBox("患者信息")
    p_grid = QGridLayout(p_group)
    p_grid.setVerticalSpacing(8)
    p_grid.setHorizontalSpacing(10)
    for c in (0, 2, 4, 6):
        p_grid.setColumnStretch(c, 0)
    for c in (1, 3, 5, 7):
        p_grid.setColumnStretch(c, 1)

    label_align = Qt.AlignRight | Qt.AlignVCenter

    # 第1行：姓名 | 性别 | 年龄 | 出生日期
    dlg.patient_name = QLineEdit()
    dlg.patient_name.setPlaceholderText("必填")
    p_grid.addWidget(QLabel("姓名 *:"), 0, 0, label_align)
    p_grid.addWidget(dlg.patient_name, 0, 1)

    dlg.patient_gender = QLineEdit()
    dlg.patient_gender.setPlaceholderText("男/女")
    p_grid.addWidget(QLabel("性别:"), 0, 2, label_align)
    p_grid.addWidget(dlg.patient_gender, 0, 3)

    dlg.patient_age = QLineEdit()
    dlg.patient_age.setPlaceholderText("自动计算")
    p_grid.addWidget(QLabel("年龄:"), 0, 4, label_align)
    p_grid.addWidget(dlg.patient_age, 0, 5)

    dlg.patient_birth = QLineEdit()
    dlg.patient_birth.setPlaceholderText("如 1965-03")
    dlg.patient_birth.textChanged.connect(dlg._calc_age)
    p_grid.addWidget(QLabel("出生日期:"), 0, 6, label_align)
    p_grid.addWidget(dlg.patient_birth, 0, 7)

    # 第2行：电话 | 身份证
    dlg.patient_phone = QLineEdit()
    p_grid.addWidget(QLabel("电话:"), 1, 0, label_align)
    p_grid.addWidget(dlg.patient_phone, 1, 1)
    dlg.patient_id_number = QLineEdit()
    p_grid.addWidget(QLabel("身份证:"), 1, 2, label_align)
    p_grid.addWidget(dlg.patient_id_number, 1, 3, 1, 5)

    # 第3行：地址
    dlg.patient_address = QLineEdit()
    p_grid.addWidget(QLabel("地址:"), 2, 0, label_align)
    p_grid.addWidget(dlg.patient_address, 2, 1, 1, 7)

    # 第4行：过敏信息
    dlg.patient_allergy = QLineEdit()
    dlg.patient_allergy.setPlaceholderText("如: 青霉素过敏")
    p_grid.addWidget(QLabel("过敏信息:"), 3, 0, label_align)
    p_grid.addWidget(dlg.patient_allergy, 3, 1, 1, 7)

    # ══════════════════════════════════════════════
    # 就诊信息 (QGridLayout) 6 列 = L1|F1 | L2|F2 | L3|F3
    # ══════════════════════════════════════════════
    v_group = QGroupBox("就诊信息")
    v_grid = QGridLayout(v_group)
    v_grid.setVerticalSpacing(8)
    v_grid.setHorizontalSpacing(10)
    for c in (0, 2, 4):
        v_grid.setColumnStretch(c, 0)
    for c in (1, 3, 5):
        v_grid.setColumnStretch(c, 1)

    # 第1行：就诊日期 | 初/复诊 | 就诊医生
    dlg.visit_date = QDateEdit()
    dlg.visit_date.setCalendarPopup(True)
    dlg.visit_date.setDate(QDate.currentDate())
    dlg.visit_date.setDisplayFormat("yyyy-MM-dd")
    dlg.visit_date.dateChanged.connect(dlg._calc_age)
    v_grid.addWidget(QLabel("就诊日期:"), 0, 0, label_align)
    v_grid.addWidget(dlg.visit_date, 0, 1)

    dlg.visit_type = QLineEdit()
    dlg.visit_type.setPlaceholderText("初诊/复诊")
    v_grid.addWidget(QLabel("初/复诊:"), 0, 2, label_align)
    v_grid.addWidget(dlg.visit_type, 0, 3)

    dlg.doctor_name = QLineEdit()
    v_grid.addWidget(QLabel("就诊医生:"), 0, 4, label_align)
    v_grid.addWidget(dlg.doctor_name, 0, 5)

    # 第2行起：长字段独占一行
    dlg.chief_complaint = QTextEdit()
    dlg.chief_complaint.setMaximumHeight(70)
    dlg.chief_complaint.setPlaceholderText("患者主诉，如: 头痛三天, 发热38.5°C")
    v_grid.addWidget(QLabel("主诉:"), 1, 0, Qt.AlignRight | Qt.AlignTop)
    v_grid.addWidget(dlg.chief_complaint, 1, 1, 1, 5)

    dlg.diagnosis = QTextEdit()
    dlg.diagnosis.setMaximumHeight(70)
    dlg.diagnosis.setPlaceholderText("诊断结果")
    v_grid.addWidget(QLabel("诊断:"), 2, 0, Qt.AlignRight | Qt.AlignTop)
    v_grid.addWidget(dlg.diagnosis, 2, 1, 1, 5)

    dlg.exam_items = QTextEdit()
    dlg.exam_items.setMaximumHeight(60)
    dlg.exam_items.setPlaceholderText("检查检验结果")
    v_grid.addWidget(QLabel("检查检验:"), 3, 0, Qt.AlignRight | Qt.AlignTop)
    v_grid.addWidget(dlg.exam_items, 3, 1, 1, 5)

    dlg.treatment_items = QTextEdit()
    dlg.treatment_items.setMaximumHeight(60)
    dlg.treatment_items.setPlaceholderText("处置项目")
    v_grid.addWidget(QLabel("处置项目:"), 4, 0, Qt.AlignRight | Qt.AlignTop)
    v_grid.addWidget(dlg.treatment_items, 4, 1, 1, 5)

    dlg.doctor_notes = QTextEdit()
    dlg.doctor_notes.setMaximumHeight(60)
    dlg.doctor_notes.setPlaceholderText("医生备注")
    v_grid.addWidget(QLabel("备注:"), 5, 0, Qt.AlignRight | Qt.AlignTop)
    v_grid.addWidget(dlg.doctor_notes, 5, 1, 1, 5)

    layout.addWidget(p_group)
    layout.addWidget(v_group)


def build_rx_page(dlg):
    """在 dlg.rx_page 上构建处方布局（整个页面可滚动）"""
    layout = QVBoxLayout(dlg.rx_page)
    layout.setSpacing(0)
    layout.setContentsMargins(0, 0, 0, 0)

    # ── 全局滚动区域（包含摘要 + 处方 + 收费） ──
    dlg._scroll_area = QScrollArea()
    dlg._scroll_area.setWidgetResizable(True)
    dlg._scroll_area.setFrameShape(QFrame.NoFrame)
    dlg._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    container = QWidget()
    cl = QVBoxLayout(container)
    cl.setSpacing(8)
    cl.setContentsMargins(8, 8, 8, 8)

    # ── 患者摘要 ──
    summary = QHBoxLayout()
    dlg.summary_label = QLabel("")
    dlg.summary_label.setStyleSheet(
        "background: #eef6ff; padding: 8px 12px; border-radius: 4px; font-size: 13px;"
    )
    summary.addWidget(dlg.summary_label, 1)

    edit_info_btn = QPushButton("✏ 修改信息")
    edit_info_btn.clicked.connect(dlg._go_back)
    summary.addWidget(edit_info_btn)
    cl.addLayout(summary)

    # ── 标题行：用药方案 + 新增一组按钮 ──
    rx_header = QHBoxLayout()
    rx_label = QLabel("用药方案与处方明细:")
    rx_label.setStyleSheet("font-weight: bold; margin-top: 4px;")
    rx_header.addWidget(rx_label)
    rx_header.addStretch()

    add_group_btn = QPushButton("➕ 新增一组")
    add_group_btn.setStyleSheet("font-weight: bold; padding: 6px 12px;")
    add_group_btn.clicked.connect(dlg._add_new_group)
    rx_header.addWidget(add_group_btn)

    history_btn = QPushButton("📋 引用历史处方")
    history_btn.setStyleSheet("padding: 6px 12px;")
    history_btn.clicked.connect(dlg._load_from_history)
    rx_header.addWidget(history_btn)
    cl.addLayout(rx_header)

    # ── 用药方案组容器（无独立滚动，由外层统一滚动） ──
    dlg._groups_container = QWidget()
    dlg._groups_layout = QVBoxLayout(dlg._groups_container)
    dlg._groups_layout.setSpacing(10)
    dlg._groups_layout.addStretch()
    dlg.group_widgets = []  # 所有 PrescriptionGroupWidget 实例
    cl.addWidget(dlg._groups_container, 1)

    # ── 收费 ──
    fee_group = QGroupBox("收费")
    fee_layout = QHBoxLayout(fee_group)

    fee_layout.addWidget(QLabel("门诊费:"))
    dlg.fee_input = QDoubleSpinBox()
    dlg.fee_input.setRange(0, 9999)
    dlg.fee_input.setDecimals(2)
    dlg.fee_input.setValue(dlg.config.consultation_fee)
    dlg.fee_input.valueChanged.connect(dlg._update_total_ui)
    fee_layout.addWidget(dlg.fee_input)
    fee_layout.addWidget(QLabel("元"))

    fee_layout.addSpacing(10)

    fee_layout.addWidget(QLabel("药品费:"))
    dlg.med_fee_input = QDoubleSpinBox()
    dlg.med_fee_input.setRange(0, 999999)
    dlg.med_fee_input.setDecimals(2)
    dlg.med_fee_input.setValue(0)
    dlg.med_fee_input.valueChanged.connect(dlg._on_med_fee_changed)
    fee_layout.addWidget(dlg.med_fee_input)
    fee_layout.addWidget(QLabel("元"))

    fee_layout.addSpacing(10)

    fee_layout.addWidget(QLabel("附加费:"))
    dlg.extra_fee_input = QDoubleSpinBox()
    dlg.extra_fee_input.setRange(0, 9999)
    dlg.extra_fee_input.setDecimals(2)
    dlg.extra_fee_input.setValue(0)
    dlg.extra_fee_input.valueChanged.connect(dlg._update_total_ui)
    fee_layout.addWidget(dlg.extra_fee_input)
    fee_layout.addWidget(QLabel("元"))

    fee_layout.addStretch()

    fee_layout.addWidget(QLabel("总金额:"))
    dlg.total_label = QLabel("0.00 元")
    dlg.total_label.setStyleSheet("font-weight: bold; font-size: 18px; color: #c0392b;")
    fee_layout.addWidget(dlg.total_label)

    cl.addWidget(fee_group)

    dlg._scroll_area.setWidget(container)
    layout.addWidget(dlg._scroll_area)
