"""语义抽取层：单一 ModelGateway + 四元组 schema + 抽取器 + 专项判定。

业务层只调 ModelGateway 的「结构化请求进、结构化结果出」接口，不碰厂商 SDK。
网关只选 OpenAI-compatible 一种协议（POST {base_url}/v1/chat/completions）。
"""
