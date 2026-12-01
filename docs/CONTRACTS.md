# 公共契约

[schemas.py](../contracts/schemas.py) 定义公共 Pydantic 模型，[interfaces.py](../contracts/interfaces.py) 定义模块协议。模型拒绝未知字段。请求和会话标识使用 UUID，时间戳含时区，服务端生成 UTC 时间。VehicleState 以非负版本表示模拟器进度。公共错误含稳定的 `code` 和可展示的 `message`。

## Step 1 R1 契约候选

契约及 OpenAPI 版本为 `0.2.0`，HTTP 路径仍为 `/api/v1`。A0 仅交付结构、验证和交换样例。现有单工具运行时继续返回旧字段，新增 `status=null` 和 `outcomes=[]`。模型请求的 `context`、工具提案的 `expected_state_version` 与追踪的步骤字段均默认 `null`。

`ExecutionPlan.calls` 保存调用顺序，最多六项。模型验证器检查不同调用间的 UUID 唯一性。JSON Schema 表达数组长度与字段形状，跨调用和跨字段的一致性由 Pydantic 验证器检查。新响应填充状态时，旧 `tool_result` 仍反映最后一次尝试，`error` 反映失败或澄清原因，跳过步骤无执行结果。未注册名称只保留于兼容的 `ToolResult.name`，显示和追踪使用受控的 `tool_name` 或 `null`。

`ContextSnapshot` 是服务端模型请求的上下文。客户端只能提供旧的 `UIContext` 提示。版本绑定由服务端形成，持久记忆、版本复检及多步执行将在获授权的后续任务中实现。

## 工具参数交接

下表给出严格参数的公共模型。所有参数对象禁止额外键。通用 `ToolCall.arguments` 保留原始提案形状，注册层和 DriveGuard 根据实际工具验证参数、权限及结果。这样合法命名的未知工具及越界数值仍会在安全入口被拒绝。

| 工具 | 参数模型 | 允许写入的模拟状态字段 |
| --- | --- | --- |
| `get_vehicle_state` | `VehicleStateArguments` | 无 |
| `set_driver_temperature` | `TemperatureArguments` | `driver_temperature_c` |
| `set_media_playback` | `MediaPlaybackArguments` | `media_playing` |
| `set_passenger_temperature` | `TemperatureArguments` | `passenger_temperature_c` |
| `set_fan_level` | `FanLevelArguments` | `fan_level` |
| `set_driver_seat_heating` | `SeatHeatingArguments` | `driver_seat_heating_level` |
| `set_ambient_light` | `AmbientLightArguments` | `ambient_light_on` |
| `set_media_volume` | `MediaVolumeArguments` | `media_volume` |

只读工具使用 `vehicle:read`，写工具使用 `vehicle:control`。当前运行的三个 Bootstrap 工具继续走原安全入口。五个新增工具在 A0 中只有参数契约。查看 [已批准草案](../management/steps/step_01/CONTRACT_DRAFT.md)。

## 生成和验证

在安装依赖的环境与仓库根目录运行 `python -m scripts.contracts.generate_schemas` 和 `python -m scripts.contracts.generate_frontend_types` 更新生成产物。用 `python -m scripts.contracts.validate_contracts` 检查 JSON Schema、OpenAPI 和 TypeScript 同步。 `contracts/fixtures` 中的成功、部分成功、拒绝及 WS 样例由 `pytest tests/contracts` 反序列化验证，供后续成员使用。

变更须保持已有路径、字段含义、枚举及版本语义兼容。破坏性变更经负责人评审并同步升级消费者。
