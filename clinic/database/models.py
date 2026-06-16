"""
数据库 ORM 模型定义

核心设计原则：
- 接诊日志 (ConsultationLog) 是系统的核心实体
- 患者信息以快照形式存入接诊日志，而非单独的患者表
  （保证医疗记录的不可篡改性 — 每次就诊时的患者信息被冻结）
- 处方明细 (PrescriptionItem) 存药品名称而非仅存 ID
  （防止药品目录变化后历史处方数据丢失）
- 药品目录 (Medicine) 作为辅助表，支撑处方录入
- Medicine.usage_count 记录使用频次，用于智能排序推荐
"""

from datetime import datetime

from sqlalchemy import (
    Column, Integer, String, Text, Float, ForeignKey, DateTime, Date,
    create_engine, Index, Numeric,
)
from sqlalchemy.orm import declarative_base, relationship, backref

Base = declarative_base()


class Medicine(Base):
    """药品目录 — 全局共享的药品信息"""
    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False, index=True, comment="药品名称")
    specification = Column(String(200), comment="规格，如 0.25g×12片")
    unit = Column(String(50), comment="单位，如 片/盒/支")
    category = Column(String(100), comment="分类，如 抗生素/降压药")
    manufacturer = Column(String(200), default="", comment="厂家/产地")
    price = Column(Numeric(10, 2), default=0.0, comment="单价（元）")
    usage_count = Column(Integer, default=0, comment="使用次数（用于排序推荐）")
    dosage_form = Column(String(100), default="", comment="药品剂型")
    sub_category = Column(String(100), default="", comment="所属类别")
    purchase_price = Column(Numeric(10, 2), default=0.0, comment="进货单价")
    approval_number = Column(String(100), default="", comment="批准文号")
    barcode = Column(String(100), default="", comment="条码")
    insurance_code = Column(String(200), default="", comment="国家医保编码")
    generic_name = Column(String(200), default="", comment="通用药名/国家医保名称")
    unit_retail = Column(String(50), default="", comment="拆零单位")
    price_retail = Column(Numeric(10, 2), default=0.0, comment="拆零售价")
    insurance_category = Column(String(100), default="", comment="医保分类")
    price_limit = Column(Numeric(10, 2), default=0.0, comment="限价")
    prescription_name = Column(String(200), default="", comment="处方名称")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")

    prescription_items = relationship(
        "PrescriptionItem", back_populates="medicine_ref"
    )

    def __repr__(self):
        return f"<Medicine {self.name} ({self.specification})>"


class ConsultationLog(Base):
    """接诊日志 — 系统的核心实体"""
    __tablename__ = "consultation_logs"

    __table_args__ = (
        Index('idx_visit_patient', 'visit_date', 'patient_name'),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ── 显示用 ID（格式化编号，如 202606152037） ──
    display_id = Column(String(20), default="", comment="显示用ID，新记录=YYYYMMDDHHmm，导入记录=YYYYMMDD+4随机数")

    # ── 患者信息快照 ──
    patient_name = Column(String(100), nullable=False, index=True, comment="姓名")
    patient_gender = Column(String(10), comment="性别")
    patient_age = Column(String(50), comment="年龄（原文，如 74岁9月）")
    patient_phone = Column(String(50), comment="电话")
    patient_id_number = Column(String(50), comment="身份证号")
    patient_birth = Column(String(20), comment="出生日期")
    patient_address = Column(String(500), comment="地址")
    patient_allergy = Column(String(500), comment="过敏信息")

    # ── 就诊信息 ──
    visit_date = Column(Date, nullable=False, index=True, comment="就诊日期")
    visit_type = Column(String(20), comment="初/复诊")
    doctor_name = Column(String(100), comment="就诊医生")
    chief_complaint = Column(Text, comment="主诉")
    diagnosis = Column(Text, comment="诊断")
    western_medicine_raw = Column(Text, comment="西/成药原文（逗号分隔）")
    chinese_medicine_raw = Column(Text, comment="中药原文（逗号分隔）")
    exam_items = Column(Text, comment="检查检验")
    treatment_items = Column(Text, comment="处置项目")
    extra_fee = Column(Numeric(10, 2), default=0.0, comment="附加费")
    doctor_notes = Column(Text, comment="医生备注")

    # ── 收费信息 ──
    consultation_fee = Column(Numeric(10, 2), default=0.0, comment="门诊费")
    total_amount = Column(Numeric(10, 2), default=0.0, comment="总金额")

    # ── 时间戳 ──
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(
        DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间"
    )

    # ── 关联 ──
    prescription_items = relationship(
        "PrescriptionItem",
        back_populates="consultation",
        cascade="all, delete-orphan",
        order_by="PrescriptionItem.id",
    )
    prescription_groups = relationship(
        "PrescriptionGroup",
        back_populates="consultation",
        cascade="all, delete-orphan",
        order_by="PrescriptionGroup.group_index",
    )

    def __repr__(self):
        return (
            f"<ConsultationLog #{self.id} "
            f"{self.patient_name} @ {self.visit_date}>"
        )


class PrescriptionItem(Base):
    """处方明细 — 一条接诊日志中的一条药品"""
    __tablename__ = "prescription_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    consultation_id = Column(
        Integer,
        ForeignKey("consultation_logs.id", ondelete="CASCADE"),
        nullable=False,
        comment="所属接诊日志 ID",
    )
    medicine_id = Column(
        Integer,
        ForeignKey("medicines.id", ondelete="SET NULL"),
        nullable=True,
        comment="关联药品 ID（可为空，防止药品删除后数据丢失）",
    )
    group_id = Column(
        Integer,
        ForeignKey("prescription_groups.id", ondelete="CASCADE"),
        nullable=True,
        comment="所属用药方案组 ID（可为空，旧数据兼容）",
    )

    # ── 数据快照 ──
    medicine_name = Column(String(200), nullable=False, comment="药品名称")
    specification = Column(String(200), comment="规格")
    dosage = Column(String(100), comment="每次用量，如 1片")
    frequency = Column(String(100), comment="频率，如 3次/日")
    duration = Column(String(100), comment="疗程，如 7天")
    quantity = Column(Float, default=0.0, comment="数量（支持小数）")
    unit_price = Column(Numeric(10, 2), default=0.0, comment="单价（元）— 开药时的价格快照")
    notes = Column(String(500), comment="用法备注")

    # ── 关联 ──
    consultation = relationship(
        "ConsultationLog", back_populates="prescription_items"
    )
    medicine_ref = relationship("Medicine", back_populates="prescription_items")
    group = relationship("PrescriptionGroup", back_populates="items")

    def __repr__(self):
        return f"<PrescriptionItem {self.medicine_name} {self.dosage}>"


class PrescriptionGroup(Base):
    """用药方案组 — 一组处方明细共享用法、频次、疗程"""
    __tablename__ = "prescription_groups"

    id = Column(Integer, primary_key=True, autoincrement=True)
    consultation_id = Column(
        Integer,
        ForeignKey("consultation_logs.id", ondelete="CASCADE"),
        nullable=False,
        comment="所属接诊日志 ID",
    )
    group_index = Column(Integer, default=0, comment="组顺序（0=第一组）")
    usage_method = Column(String(200), default="", comment="用法，如 口服/外用")
    frequency = Column(String(100), default="", comment="频次，如 3次/日")
    duration = Column(String(100), default="", comment="疗程，如 3天")
    notes = Column(String(500), default="", comment="组备注，如 饭后服用")

    # ── 关联 ──
    consultation = relationship(
        "ConsultationLog", back_populates="prescription_groups"
    )
    items = relationship(
        "PrescriptionItem",
        back_populates="group",
        cascade="all, delete-orphan",
        order_by="PrescriptionItem.id",
    )

    def __repr__(self):
        return (
            f"<PrescriptionGroup #{self.id} "
            f"{self.usage_method} | {self.frequency} | {self.duration}>"
        )
