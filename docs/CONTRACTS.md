# 公共契约

[schemas.py](../contracts/schemas.py) 定义公共 Pydantic 模型，[interfaces.py](../contracts/interfaces.py) 定义模块协议。模型拒绝未知字段。请求和会话标识使用 UUID，时间戳含时区，后端生成 UTC 时间。VehicleState 以非负版本表示模拟器进度。公共错误含稳定 `code` 和可展示 `message`。

在安装依赖的环境与仓库根目录，运行 `python -m scripts.contracts.generate_schemas` 和 `python -m scripts.contracts.generate_frontend_types` 更新产物。用 `python -m scripts.contracts.validate_contracts` 验证。 `contracts/fixtures` 下的骨架示例未参与运行或验证。

变更须保持已有路径、字段含义、枚举及版本语义兼容。破坏性变更经负责人评审并同步升级消费者。
