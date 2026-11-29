# Navigator 服务器 Docker 部署

## 服务

- 公司 PostgreSQL：数据库 `milogin_center`；`public` 保存共享身份，`prospector` 保存 CRM，`navigator` 保存运价业务。主机、端口、用户、密码和 schema 由 KMS/环境变量注入。
- `postgres`：仅用于本机演练的 `local-db` profile，生产不启动。
- `navigator-api`：台账、审核、销售查询、中心和下载接口，端口 `8795`。
- `navigator-orchestrator`：调度器、Trace 和运价提取 Worker，端口 `8797`。
- `migrate-ledger`：一次性把受控 SQLite 来源迁入空 PostgreSQL，不参与常驻运行。

## 首次部署

1. 由管理员在 Prospector 公司仓库按顺序执行 `deployment-templates/company-postgres-tables.sql` 和 `deployment-templates/company-postgres-programmable.sql`。前者建立两个产品共用的表、索引、迁移记录和种子，后者补齐函数、触发器与视图；DMS 不能稳定解析可编程对象时，由 DBA/迁移平台直接执行完整脚本。
2. 复制 `.env.example` 为 `.env`，通过受保护环境设置 `FREIGHT_POSTGRES_*`（包括 `FREIGHT_POSTGRES_SCHEMA=navigator`）、中心地址、Agent Token、Trace 公网 Host 和端口映射。
3. 用反向代理提供两条 HTTPS 入口：台账 `https://rates.example.com/` 指向 `8795`，Trace 指向 `8797`。
4. 启动 API（不再启动本地数据库）：

```text
docker compose up -d navigator-api
```

5. 将受控 `freight_manual.db` 放入 `deploy/seed/`，迁移一次：

```text
docker compose --profile tools run --rm migrate-ledger
```

6. 启动 Trace 服务：

```text
docker compose up -d navigator-orchestrator
```

## 自动采集

`NAVIGATOR_WORKERS_ENABLED` 默认 `false`。服务器必须准备 Linux 版 `codex` 和 `dws` 到 `deploy/tools/`，完成 DWS 登录、模型网关检查和单群 canary，再把该值改为 `true` 并重启编排器。

启用前不得声称全自动采集已经可用；API、人工审核和 Trace 与 Worker 开关是不同验收状态。

## 持久化与安全

- 公司 PostgreSQL、`navigator-images`、`navigator-runtime`、`navigator-downloads` 必须备份；`navigator-postgres` 只属于本地演练。
- 不把 `.env`、Token、SQLite 源库、图片运行数据或日志提交到仓库。
- `FREIGHT_ORCHESTRATOR_ALLOWED_HOST` 必须填写真实 Trace Host，不能放宽成任意 Host。
- 正式数据中心切换前需要在隔离 PostgreSQL 完成行数、主键和摘要校验，并获得维护窗口。
