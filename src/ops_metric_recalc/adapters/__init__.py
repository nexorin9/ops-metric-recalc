"""取数适配层：HTTP / Oracle 只读视图 / 文件投递三形态归一到 IndicatorFact。

三形态产出同一内部结构，conformance 测试逐字段相等。凭据走环境变量，
替身只在 tests/。取数来源白名单（R6）在入口校验，人工填数一律拒算。
"""
