# 冬珀标识·无障碍门牌码版本显隐

基础设施 / 数据库 · MySQL 不可见列与客户端兼容回滚 · 小型纯后端服务

冬珀标识的 7 人门牌制作组按门号分批印制门牌。导览方要新增无障碍引导码，原打单端仍用 SELECT * 和无列名写入。语义切换需要判断哪些端能在列隐藏时升级、显列后会不会改变响应顺序和写入绑定，以及回退为隐藏时已升级端能否继续工作。制作负责人据每端适配清单签发显列安排。

## 模块

1. 门牌和客户端版本登记
2. 暗列读写合同差异
3. MySQL 显隐回合验证
4. 显列与回退交接

## 核心机制

在 MySQL 8.0 InnoDB 隔离临时表使用原生 INVISIBLE 列和 ALTER TABLE 切换显隐，逐一运行通配和具名读写，用真实报错和落表内容比对 Python 预测。验证当前合同、升级合同、显列和重新隐藏五个阶段。

样本仅涉及门号、门牌字样和引导码三列。试验不连接正式门牌库。具名写入省略引导码时使用显式默认值，回执单列该状态供升级负责人复核。

### 证据复用与显列许可

- **每端实测、按端失效。** 实测证据按「端名 + 在册合同指纹 + 试验表指纹」存放。某端合同任一字段更新即生成新指纹，只有该端旧证据失效；其余端证据照用。
- **表变则全端重测。** 试验表的列顺序或默认值同样进入指纹。两者任一变化，所有端指纹随之改变，历史实测不再匹配，必须重测。
- **跨发布单复用。** 发布单不进入证据键，因此同一合同、同一试验表下的实测可被后续发布单直接复用。
- **签发守卫。** `POST /api/permits` 在单个事务内对在册版本行与试验表行加锁，只有在册版本指纹与当前试验表指纹都等于该端合格实测时的取值，才写入许可；否则返回 409 及原因（`no_evidence`、`registration_changed`、`trial_table_changed`、`evidence_incompatible` 等）。
- **历史只读。** 许可表仅追加，每行快照签发时的指纹与表形状；`GET /api/permits` 与 `GET /api/permits/{client}` 只供回读，后续登记或表变更不会改写历史。

新增或调整的接口：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/trial-table` | 读取当前试验表形状与指纹 |
| PUT | `/api/trial-table` | 管理员安装新试验表形状（变更版本号并使全端证据失效） |
| GET | `/api/registrations` | 读取各端在册版本指纹 |
| POST | `/api/permits` | 签发显列许可（操作员或管理员） |
| GET | `/api/permits` | 回读许可历史，可按 `client`、`ticket` 过滤 |
| GET | `/api/permits/{client}` | 回读该端最近一次许可 |

## 启动

```bash
cp .env.example .env
docker compose up --build -d --wait
docker compose exec -T backend python -m scripts.seed_demo
```

API 网关 `http://127.0.0.1:18281`。直接后端端口为 `19281`，数据库端口为 `17781`。
查看 `/health`、`/api/profile` 和 `/openapi.json`。各端口默认仅监听本地回环地址。

| 服务 | 职责 |
|---|---|
| gateway | NGINX API 反向代理 |
| backend | Python 3.11、FastAPI、Pydantic、SQLAlchemy |
| worker | SQL 持久队列、业务执行和运行证据 |
| db | MySQL 8.0 / 输入、任务、证据和审计 |
| redis | Worker 心跳与依赖健康 |

## 演示权限

三个账户共用本地演示密码 `Xuzhe-lab-2026`。关闭 `SEED_DEMO` 后启动时跳过演示种子。
如需接入其他客户端，使用实际配置覆盖示例签名密钥及数据库口令。

| 账户 | 能力 |
|---|---|
| `viewer@demo.local` | 读取输入、任务和下载已完成证据 |
| `operator@demo.local` | 读取并提交输入和执行任务 |
| `admin@demo.local` | 以上权限及读取审计记录 |

## 业务交班剧本

1. 访问 `http://127.0.0.1:18281/health`，确认数据库与 worker 就绪。
2. POST `/api/auth/login` 取得操作员 JWT。随后的鉴权请求使用 `Authorization: Bearer <access_token>`。
3. GET `/api/batches` 获取交班样本 ID，再 GET `/api/batches/{id}` 读取输入和校验和。
4. POST `/api/batches` 保存这次交班快照，请求示例如下。
5. POST `/api/runs` 携带 `{"input_id":"<新批次 ID>"}` 创建后台执行。
6. GET `/api/runs/{id}` 直到状态为 `succeeded`。对 HALL-N4 的不可见列发布试跑，待 PRINT-PANEL 调整契约后再核准显露，显露后的失败证据交给值班员。
7. GET `/api/runs/{id}/export` 下载 JSON。管理员可以从 `/api/audit` 查到创建、排队和完成记录。

```json
{
  "label": "交班验证",
  "data": {
    "rollout_ticket": "PLAQUE-ACCESS-1129",
    "default_access_code": "PENDING",
    "representative": {
      "door_id": "HALL-N4",
      "label_text": "北四门",
      "access_code": "ACCESS-N4"
    },
    "consumers": [
      {
        "current": {
          "name": "PRINT-PANEL",
          "read_style": "star",
          "read_columns": [
            "door_id",
            "label_text"
          ],
          "write_style": "positional",
          "write_columns": [
            "door_id",
            "label_text"
          ]
        },
        "proposed": {
          "name": "PRINT-PANEL",
          "read_style": "named",
          "read_columns": [
            "door_id",
            "label_text",
            "access_code"
          ],
          "write_style": "named",
          "write_columns": [
            "door_id",
            "label_text",
            "access_code"
          ]
        }
      },
      {
        "current": {
          "name": "WAYFINDING",
          "read_style": "named",
          "read_columns": [
            "access_code",
            "door_id"
          ],
          "write_style": "none",
          "write_columns": []
        }
      }
    ]
  }
}
```

## 目录与配置

- `backend/src/domain/` 包含业务规格、输入、样本和机制实现。
- `backend/src/routes/`、`services/`、`repositories/` 对应接口、执行和存取。
- `backend/src/models.py` 定义用户、批次、任务、运行证据、审计、在册版本、实测证据、许可与试验表配置。
- `backend/src/constants.py` 和 OpenAPI 定义角色与运行状态。任务状态依次为 queued、running、succeeded 或 failed。
- `.env.example` 包含回环端口、数据库驱动、Redis 地址、JWT 与 seed 配置。后端默认连接 `db:3306`；如需覆盖，可设置 `DB_HOST` 和 `DB_CONNECT_PORT`（与宿主机映射端口 `DB_PORT` 区分）。
- 开发时可以用 `docker compose up -d --build backend worker` 单独迭代 Python 服务。BI 或其他下游可读取导出的 JSON。
- 停止并清除本次演示数据使用 `docker compose down -v --remove-orphans`。

## 测试

```bash
cd backend
# 纯域规则（无需数据库）
python -m pytest tests -q
# 追加证据复用与签发集成测试：指向一个 MySQL 8 / MariaDB 库
TEST_DATABASE_URL=mysql+pymysql://scenario:local-scenario-2026@127.0.0.1:17781/scenario \
    python -m pytest tests -q
```

集成测试会清空并重建其目标库的表，请指向专用测试库。未设置 `TEST_DATABASE_URL` 时，集成用例自动跳过。

## 许可证

本批项目使用 MIT License，见 LICENSE。
