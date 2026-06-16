"""
表格列索引常量 — 所有 UI 表格的列位置定义在此处修改
"""

# ═══════════════════════════════════════════════════════
# 接诊日志列表 — ConsultationWidget (list_widget.py)
# 共 19 列: ID(隐藏) + 18 可见列
# ═══════════════════════════════════════════════════════
COL_CONSULT_ID = 0          # 隐藏
COL_CONSULT_DATE = 1        # 就诊日期
COL_CONSULT_NAME = 2        # 患者姓名
COL_CONSULT_GENDER = 3      # 性别
COL_CONSULT_AGE = 4         # 年龄
COL_CONSULT_ID_NUMBER = 5   # 身份证
COL_CONSULT_PHONE = 6       # 电话
COL_CONSULT_ADDRESS = 7     # 地址
COL_CONSULT_DOCTOR = 8      # 就诊医生
COL_CONSULT_VISIT_TYPE = 9  # 初/复诊
COL_CONSULT_DIAGNOSIS = 10  # 诊断
COL_CONSULT_WESTERN_MED = 11   # 西/成药
COL_CONSULT_CHINESE_MED = 12   # 中药
COL_CONSULT_EXAM = 13       # 检查检验
COL_CONSULT_TREATMENT = 14  # 处置项目
COL_CONSULT_EXTRA_FEE = 15  # 附加费
COL_CONSULT_FEE = 16        # 门诊费
COL_CONSULT_TOTAL = 17      # 总金额
COL_CONSULT_MED_COUNT = 18  # 药品数

# ═══════════════════════════════════════════════════════
# 处方编辑表 — ConsultationEditDialog (edit_dialog.py)
# 共 9 列
# ═══════════════════════════════════════════════════════
COL_RX_NAME = 0        # 药品名称
COL_RX_SPEC = 1        # 规格
COL_RX_PRICE = 2       # 单价(元)
COL_RX_DOSAGE = 3      # 用量
COL_RX_FREQ = 4        # 频次
COL_RX_DURATION = 5    # 疗程(天)
COL_RX_QTY = 6         # 数量
COL_RX_AMOUNT = 7      # 金额(元)
COL_RX_NOTES = 8       # 备注

# ═══════════════════════════════════════════════════════
# 处方查看表 — ConsultationViewDialog (view_dialog.py)
# 共 7 列
# ═══════════════════════════════════════════════════════
COL_VIEW_RX_NAME = 0     # 药品名称
COL_VIEW_RX_SPEC = 1     # 规格
COL_VIEW_RX_DOSAGE = 2   # 用量
COL_VIEW_RX_FREQ = 3     # 频次
COL_VIEW_RX_DURATION = 4 # 疗程
COL_VIEW_RX_QTY = 5      # 数量
COL_VIEW_RX_PRICE = 6    # 单价(元)

# ═══════════════════════════════════════════════════════
# 药品目录表 — MedicineWidget (medicine_widget.py)
# 共 28 列（部分隐藏）
# ═══════════════════════════════════════════════════════
COL_MED_ID = 0               # 药品编号
COL_MED_NAME = 1             # 药品名称
COL_MED_SPEC = 2             # 药品规格
COL_MED_DOSAGE_FORM = 3      # 药品剂型
COL_MED_CATEGORY = 4         # 药品分类
COL_MED_SUB_CATEGORY = 5     # 所属类别
COL_MED_MANUFACTURER = 6     # 厂家/产地
COL_MED_UNIT = 7             # 售卖单位
COL_MED_PURCHASE_PRICE = 8   # 进货单价
COL_MED_PRICE = 9            # 售卖单价
COL_MED_UNIT_RETAIL = 10     # 拆零单位
COL_MED_PRICE_RETAIL = 11    # 拆零售价
COL_MED_APPROVAL = 12        # 批准文号
# 13 = 基药分类（无对应字段，隐藏）
COL_MED_BARCODE = 14         # 条码
COL_MED_INSURANCE_CODE = 15  # 国家医保编码
COL_MED_GENERIC_NAME = 16    # 国家医保名称
COL_MED_INSURANCE_CAT = 17   # 医保分类
# 18 = 限制用药说明（隐藏）
COL_MED_PRICE_LIMIT = 19     # 限价
# 20 = 拼音简码（隐藏）
# 21 = 五笔简码（隐藏）
# 22 = 通用药名（隐藏）
COL_MED_PRESCRIPTION_NAME = 23  # 处方名称
# 24-27 = 无对应字段（隐藏）

# ═══════════════════════════════════════════════════════
# 药品选择器表 — MedicinePickerDialog (medicine_widget.py)
# 共 6 列
# ═══════════════════════════════════════════════════════
COL_PICKER_ID = 0             # ID（隐藏）
COL_PICKER_NAME = 1           # 药品名称
COL_PICKER_SPEC = 2           # 规格
COL_PICKER_MANUFACTURER = 3   # 厂家/产地
COL_PICKER_UNIT = 4           # 单位
COL_PICKER_PRICE = 5          # 单价(元)
