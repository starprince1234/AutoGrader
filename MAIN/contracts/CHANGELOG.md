# 契约变更历史

本文件记录 `MAIN/contracts/**` 的每一次变更。变更规程见 `../docs/contracts/change-protocol.md`。

**规则**

1. 契约内容变更**必须**在此追加一条，且必须在**同一改动批次**内完成。
2. 所有 `openapi/*.yaml` 与 `asyncapi/events.yaml` 的 `info.version` 必须一致。
3. 摘要必须由 `python -m autograder_host.checks` 计算得出，**不得手填**。
4. 任何契约变更都必须同步更新四个模块的 `contracts.lock`（版本 + 摘要）。遗漏即集成失败。
5. **不允许**保留兼容层、字段别名、双写或降级路径。

---

## 0.45.0 — 运维播报：把各模块的运维信息变成分层、说人话的状态报告

- **类型**：新增端点与 schema（`openapi/ops.yaml`），无字段删除、无迁移
- **状态**：有效
- **背景**：日志中心（0.42.0）给运维的是原料——计数、静默时长、存储占用、事件流。要据此判断
  "到底坏没坏、有多严重、下一步做什么"，仍然要靠会看日志的人。新增 `POST /api/v1/ops/insights`：
  一次点击，服务端把各模块的健康与近期错误聚成事实，交给模型写一份**非工程师也能读**的状态报告。
- **变更**：
  - 新端点 `POST /api/v1/ops/insights`（`operationId: generateOpsInsight`，标签 `ops-insights`，
    权限与日志读取相同：管理员看全平台，教师只看自己课程范围）。
  - 新 schema：`OpsInsightReport`、`OpsInsightLayers`、`OpsInsightFinding`、`OpsInsightLayer`。
  - 全部契约版本同步至 `0.45.0`。
- **语义**：
  - 四层按**紧迫程度**降序：`critical` > `warning` > `notice` > `healthy`；层内为空是**空数组**
    （不是 `null`、不是缺键），前端据此直接显示"无"。
  - **每个模块（B1..B5、MAIN）在四层里恰好出现一次**：模型漏掉的模块由服务端补成 `healthy`，
    重复的只保留第一次出现。因此"严重告警为空"说的是平台没有严重问题，而不是模型没提到。
  - 严重度按**对用户的影响**判定，不按日志级别：模块不可用 / 可能丢数据 / 日志存储耗尽 /
    日志管道本身在丢记录 → `critical`；用户会察觉但不阻塞、可重试的失败 → `warning`；
    趋势、接近上限、一次性失败 → `notice`；窗口内无异常证据 → `healthy`。
  - `status: unavailable` 表示本部署没配模型，是**部署事实而不是错误**（此时 `layers` 全空、
    `summary` 说明原因）；模型调用失败才是 `502`（`application/problem+json`，只带分类，绝不回显响应体）。
  - 报告是**建议**：不改路由、不改重试、不改任何已发布状态。
- **影响**：
  - **MAIN**：新增 `POST /api/v1/ops/insights`（`autograder_host/logs/insights.py` + 路由），
    事实来自插件健康报告与 `logs.log_events`；模型客户端从 B3 移到 Platform SDK
    （`autograder_platform.llm_client`），因为宿主与 B3 两个进程现在共用同一个 provider 合约。
  - **B1**：日志中心新增「AI 运维播报」面板与按钮，按四层渲染，空层显示"无"。
  - B2/B3/B4/B5：无接口影响；B3 只是把 `llm_client` 的导入来源换成 SDK（行为不变、
    `DRAFT_PROMPT_VERSION` 不变）。
- **0.45.0 追加（拒绝原因明细）**：
  - 新增只读端点 `GET /api/v1/evaluation-runs/{evaluation_run_id}/rejection-details`
    （`operationId: getEvaluationRejectionDetails`）与 `EvaluationRejectionDetails` schema。
  - 被拒绝的运行没有评测报告，但静态/安全发现已经落库；该端点原样返回这些已记录事实，
    不重跑检查、不重算结论。无字段删除、无迁移。
  - 影响：B1 在“评测详细”的拒绝状态展示简版原因；B2 只增加只读查询；其它模块无关。

---

## 0.44.0 — 邮件记录：人工处置过的记录离开「待处理」

- **类型**：语义修正（`MailRecordCategory` 的 `processed`/`pending` 判定；无字段删除、无迁移、无历史回填）
- **状态**：有效
- **背景**：教师端「邮件记录」（0.39.0）按"这封信是不是一次真实提交尝试"分类，**不看**老师有没有处置过。
  「打回 / 标记作废」按钮恢复后问题暴露：打回或作废后的记录刷新后仍留在「待处理」，待办队列永远
  排不空——而打回本身已经成功（处置落库、失败通知已发出）。根因是读侧分类与写侧处置是两套互不
  相干的事实。
- **变更**（只改描述，不动任何 schema、字段或枚举）：
  - `openapi/b2.yaml` `listMailRecords`：`pending` 增加"**尚未**被教师处置"这一条；`processed`
    扩为两类来源——(a) 变成提交的邮件（`reason_code` 为 `null`），(b) 教师已打回/作废的隔离记录
    （`reason_code` 保留收件时的原因）；并写明处置是队列的终点、且不重写收件事实。
  - `MailRecordView`：`reason_code`、`course_id`/`section_id`、`assignment_id`/`student_id` 的说明按
    "提交来源 / 人工处置来源"分别写清（处置来源的 `assignment_id` 只是这封信曾尝试的作业，**不是**
    一份存在提交的作业）。
  - 全部契约版本同步至 `0.44.0`。
- **语义**：
  - `settled = resolved IS TRUE`（任何结论，含 `completed`）；`disposed = settled AND (resolution IS NULL
    OR resolution <> 'completed')`；`pending = attempt AND NOT settled`；
    `other = NOT attempt AND NOT settled`；`processed = 提交来源 ∪ disposed`。
  - 用 `settled` 而不是 `disposed` 来排 `pending`：一封 `completed` 的信确实变成了提交（由
    `email_verifications` 列在 `processed`），若只排 `disposed`，它会同时留在 `pending` 里——队列里
    永远有一条谁也处理不掉的记录。`completed` 又不能算 `disposed`，否则同一封信会在同一个 tab
    出现两行。
  - 三态仍然互斥；`processed` 现在是**两个来源的并集**（提交 ∪ 人工处置），分页在 SQL 里
    `UNION ALL` 后统一按 `(时间, id)` 倒序取页，两个分支各自先按同一个游标裁剪——在 Python 里
    各取一页再合并会把"某一来源的第一页"当成全局第一页。
  - 行级授权不变：提交来源按提交所属课程，人工处置来源按隔离记录自己证明的课程（与
    `pending`/`other` 同一套谓词）。
- **影响**：
  - **B2**：`intake/mail_records.py` 的分类谓词与 `processed` 查询（此前只查 `email_verifications`）。
  - **B1**：`processed` 行若 `reason_code` 非空，它就是人工处置过的记录——显示原因而不是
    "查看作业"链接（那封信没有提交可看）；三态文案与测试同步。
  - B3/B4/B5：无影响。

---

## 0.43.0 — 名单导入支持 XLS/PDF、表头定位与课程信息核对

- **类型**：最小新增（扩展 `media_type` 枚举与 `RosterImportPreview` 可选预览字段，无破坏性字段删除）
- **状态**：有效
- **变更**：
  - `schemas/roster-import.schema.json`：`media_type` 新增 `application/vnd.ms-excel`（`.xls` BIFF，魔数 `D0 CF 11 E0`）与 `application/pdf`（文本型 PDF，魔数 `%PDF-`），并更新格式识别说明。
  - `openapi/b4.yaml`：
    - 更新 `createRosterImport` 与 `confirmRosterImport` 说明：支持 CSV/XLSX/XLS/PDF、前 30 行内自动定位表头行、元信息区课程信息核对，且 `course_verification.status == mismatched` 时 `confirmRosterImport` 返回 `422` 阻断写入；
    - `RosterImportPreview` 新增可选属性 `header_row_number`、`document_metadata`（`RosterDocumentMetadata`）、`course_verification`（`RosterCourseVerification`）与 `warnings`。
  - 全部契约版本同步至 `0.43.0`。

## 0.42.0 — 题目 IO 类型（`io_type`）与可见附件 / 用例级文件

- **类型**：题目级不可变类型 + 附件可见性 + 用例级文件 + 废弃 `adapter_kind_changed` 移除
- **状态**：有效
- **变更**：
  - 新增 `schemas/io-type.schema.json` 与 `common.yaml#/components/schemas/IoType`（`stdin | file | callable`）。
  - `schemas/evaluation-package.schema.json`：`adapter.files[]` 新增 `student_visible`（默认 `false`）；`tests[]` 新增可选 `files`（用例级输入/期望产出文件）；`adapter.callable` 明确 bash `source` 约定。
  - `schemas/evaluation-report.schema.json`：新增可选 `io_type`。
  - `openapi/b3.yaml`：
    - `QuestionPublic`、`QuestionVersionPublic`、`QuestionLearningContext` 新增 `io_type`；`QuestionVersionPublic` 新增 `visible_fixtures`、`io_spec`；`QuestionDraftInput` 支持可选 `io_type`（必须等于 `adapter.kind`）；
    - `listQuestions` 新增 `io_type` 过滤参数；`QuestionTagCoverage` 新增 `by_io_type` 分组统计；
    - `AssignmentPublic` 新增 `question_items`（含 `question_version_id`, `question_id`, `title`, `language`, `io_type`）；
    - `FixtureUploadInput` / `FixtureUploadResult` / `FixtureContentItem` 新增 `student_visible` 与可选 `test_case_id`；`TestCaseInput` 新增可选 `files`；
    - 新增 `GET /api/v1/question-versions/{question_version_id}/fixtures/{fixture_id}/download`（仅下载 `student_visible=true` 的 `input` 附件）；
    - **移除** `RevisionDiff.adapter_kind_changed`（改为新建版本变更 `adapter.kind` 直接拒绝）。
  - `openapi/b2.yaml`：`ReferenceVerification` 增加 `io_type`。
  - 全部契约版本同步至 `0.42.0`。

## 0.41.0 — 统一日志中心契约（`log-record.schema.json` 与 `openapi/ops.yaml`）

- **类型**：最小新增（新增共享日志信封 schema 与 `ops` OpenAPI 契约，无破坏性字段删除）
- **状态**：有效
- **变更**：
  - 新增 `schemas/log-record.schema.json`：定义 B1–B5 与 MAIN 统一入库的运行日志信封（`timestamp`/`level`/`event`/`producer`/`process` 必填，`request_id`/`correlation_id`/UUID 主体/`stage`/`fields`/`truncated` 可选）。
  - 新增 `openapi/ops.yaml`：定义 `GET /api/v1/ops/logs`（游标检索）、`GET /api/v1/ops/logs/trace/{trace_id}`（跨模块链路追踪）、`GET /api/v1/ops/logs/summary`（总览与丢弃/容量状态）、`POST /api/v1/ops/logs/exports`（JSONL/CSV 流式导出）、`POST /api/v1/logs/client`（已登录会话浏览器日志批量上报）。
  - 版本 `0.40.0 → 0.41.0`：`common.yaml`、`b2.yaml`、`b3.yaml`、`b4.yaml`、`b5.yaml`、`ops.yaml` 与 `asyncapi/events.yaml` 同步。

## 0.40.0

- **`PATCH /api/v1/questions/{question_id}` 新增 `course_id` 查询参数（B3）**：「另存为新版本」时
  可以把题目移到另一门课。只与 `as_new_version=true` 一起生效（题目归属属于身份，不允许在一次
  原地草稿编辑里悄悄搬走，否则 `409`），并且调用方需要对**当前课程与目标课程**都有写权限
  （否则 `403`）。前端「课程」下拉改成可选课程的可搜索下拉后，靠它保存新的归属。

## 0.39.0 — 教师端邮件记录：已处理 / 待处理 / 其他三态

- **类型**：最小新增（一个新 GET 路径 + 一个响应 schema + 一个被复用的原因码 schema；无字段删除、无历史回填）
- **状态**：有效
- **背景**：教师端「邮件提交」页此前只列“隔离记录”，用 `resolved`/`held` 与 19 个原因码表达状态；0.38.0 又加了「打回」。对老师而言，页面里既没有“邮件已经成功提交”的记录，也读不出“这封邮件到底算不算一次提交”，分类与“查看邮件记录”的用途不符。用户要求该功能明确为**查看邮件记录**，只保留三种分类：已处理 / 待处理 / 其他。
- **变更**：
  - `openapi/b2.yaml` 新增 `GET /api/v1/intake/mail-records?category=processed|pending|other`（`listMailRecords`），按记录时间倒序、课程游标分页。
  - 新增 `MailRecordView`：`record_id`、`category`、`subject`、`received_at`、`course_id`/`section_id`、`assignment_id`、`student_id`、`reason_code`；不含正文、附件内容、发件地址与答案。
  - 新增 `IntakeReasonCode` 命名 schema（原 `IntakeQuarantineView.reason_code` 的内联 19 项 enum 改为引用它），让隔离视图与新记录视图共用**同一份**封闭原因码词表。
  - 三态语义写进契约：`processed` = 核验码通过并已生成为作业提交（可直接进作业界面查看）；`pending` = 收到的是真实提交尝试但未列入作业（正文五行格式通过，或发件地址属于已注册账号），`reason_code` 说明失败原因；`other` = 其余全部（广告垃圾、无/未知核验码、正文格式不合格、报文/附件闸门拒绝）。
  - 行级授权沿用隔离列表：`processed` 按提交所属课程/课序，`pending`/`other` 按隔离记录已证明的课程关联；未关联行仅管理员可见，越界课程 403。
- **动机**：教师能在一个页面回答“哪些邮件已经变成作业提交、哪些是没进来的真实提交、哪些是垃圾/格式不对”，并从已处理记录直接进入作业界面查看；不再需要理解隔离原因码与人工处置状态。0.38.0 的「打回」端点与数据保留不变（本变更不改其语义），只是记录页不再以处置状态作为分类。

---

## 0.38.0 — 作业显式目标（`AssignmentTarget`）与邮件失败「打回」通知

- **类型**：P2 语义回归 + 最小新增（作业目标从"课程级"改回显式课序/学生；新增一个端点与两个 schema；
  `IntakeQuarantineView` 增加 `sender` 与枚举值 `rejected`；无字段删除、无历史回填）
- **状态**：有效
- **背景**：
  1. v0.32.0 把作业改成"课程级"：`AssignmentPublic` 没有课序/学生字段，一门课的作业自动覆盖全部课序与
     班级，老师无法只发给某几个课序或某几个学生。老师现在要求**显式目标**，不再用"课程级作业"冒充。
  2. 复核页把邮件结果折叠成"提交成功 / 提交失败"之后，失败记录没有出口：老师只能把它标记作废，
     而"要不要告诉发件人、发件人是否知道自己的提交失败了"，平台既没有动作，也没有记录。
- **变更**：
  - `openapi/b3.yaml`：新增 `AssignmentTarget`（`section_ids`/`student_ids`，两轴**相交**，皆空 = 全课程）；
    `AssignmentPublic` 新增必填 `target`；新增 `CreateAssignmentRequest`（`target` 可选，省略 = 全课程）；
    `AssignmentInternal` 新增 `section_ids`/`student_ids`（缺键 = 全课程，供 B2 与 B4 名单求交）。
  - `openapi/b2.yaml`：新增 `POST /api/v1/intake/quarantines/{intake_quarantine_id}/reject`
    （`rejectIntakeQuarantine`，可选 `note`，200 返回新 schema `IntakeQuarantineRejection`）；
    `IntakeQuarantineView` 新增必填 `sender`（历史行为 `null`），`resolution` 枚举新增 `rejected`。
  - `openapi/b4.yaml`：新增 `POST /api/v1/internal/course-targets/validate`
    （`validateCourseTargets`，`CourseTargetValidationRequest` → `CourseTargetValidation`）：
    目标 id 是否属于该课程是名单事实，只有 B4 能回答，必须在 B3 写作业**之前**问；
    `AssignmentNotificationRequest` 增加可选 `section_ids`/`student_ids`，发布通知的受众
    由"课程当前名单"改为"课程当前名单 ∩ 目标"，与提交准入用同一份过滤。
  - 版本 `0.37.0 → 0.38.0`：`common.yaml`、`b2.yaml`、`b3.yaml`、`b4.yaml`、`b5.yaml` 与
    `asyncapi/events.yaml` 同步。
- **语义**：
  - `target` 是**当前名单上的过滤，不是冻结快照**：读取/提交那一刻按 B4 的在读名单求值，退课即不再可见、
    也不能提交；课序与学生两轴取交集，指定学生必须属于该课程。
  - 越权目标由**服务端**拒绝（422），不做前端过滤：`section_id`/`student_id` 必须属于该课程；重复 id
    同样 422（`uniqueItems`），不静默去重。
  - 目标只在 `AssignmentInternal` 这一处穿过：B2 在网页提交、邮件建码、邮件入库三条路径上共用同一个
    `audience ∩ B4 enrollment` 判定；B4 的发布/提醒受众用同一份交集，避免"通知发全班、提交只允许目标学生"。
  - 目标 id 由 B4 判定（`validateCourseTargets`），不由 B3 猜：B3 只存目标，不持有名单。越权目标在
    **写作业之前**被拒（422，`detail` 列出越界 id），不会出现"作业建好了、目标却是非法的"半截状态。
  - 未提供 `target` 的作业（含全部历史作业）= 全课程，**不回填、不猜测**。
  - `AssignmentPublic.target` **按角色投影**：教师看到存储的目标；学生看到的 `section_ids` 不变，
    但 `student_ids` 只保留**自己**那一个（学生本来就必须在目标内才能读到该作业，否则 403）。
    完整名单对学生的唯一增量是"同班被点名的同学 id"，那正是本模块一直挡在公开响应外的学生身份。
  - 「打回」= 处置 + 向**原发件地址**发失败通知。通知失败不回滚处置、不返回 500：响应用
    `notification` 字段如实说 `queued` / `unavailable`，页面据此写"已打回，但通知没发出去"。
  - 打回记 `resolution=rejected`，与 `dismissed`（作废）分开：前者是"提交失败且已通知发件人"，合并会让
    页面无法回答"学生被告知了吗"。已处置记录再次处置返回 409，第二次调用不会发第二封信。
  - 发件地址是记录自己的事实（`sender`，历史行为 `null`），不从邮箱、主题、行级课程范围或请求推导；
    没有地址的行打回后只能是 `unavailable`，而不是改寄一个"看起来合理"的地址。
- **影响**：
  - **B3**：写路径按 `target` 写 `b3.assignment_sections`/`b3.assignment_students`（先删后插，0 行 =
    全课程），校验目标 ⊆ 课程；读模型输出 `target`；学生列表按目标收窄。
  - **B2**：`_require_assignment()` 之后与 B4 名单求交（网页/建码/邮件三条路径共用）；
    打回（`resolution=rejected`）+ 向**原发件地址**发失败通知，响应如实说 `queued`/`unavailable`；
    `IntakeQuarantineView` 输出 `sender`（历史行 `null`）。
  - **B4**：新增内部目标校验端点；发布通知的受众按目标收窄（与提交准入同一份过滤）。
  - **B1**：契约类型重新生成；复核页「打回」按钮、确认弹窗与 `queued|unavailable` 提示，
    「已打回」与「已作废」分开显示。（`AssignmentComposer` 的课序多选/指定学生仍未做，属下一批。）
- **签名与数据**：
  - B3 迁移 `20261108_0012`（`assignment_sections`/`assignment_students`，**不加**"至少一行"约束，
    0 行 = 全课程；历史作业不写行）。
  - B2 迁移 `20261107_0023`（`intake_quarantines` 增加 `sender`，历史行 `NULL`；放宽
    `ck_intake_quarantines_decision` 与 `ck_intake_quarantines_decision_audit` 以容纳 `rejected`）。
- **兼容性**：`AssignmentPublic.target` 是必填新增，属**有意破坏性变更**——B3 的新响应必须同时上线。
  `AssignmentInternal` 的两个新键是按名读取的附加事实，旧 B2 忽略它们即"全课程"，不会误收窄。
  不保留"课程级/目标级"两套并行语义，也不保留双写。
- **改号**：本节原按本地基线写作 0.35.0；合入时上游已发布 0.35.0 / 0.36.0 / 0.37.0，
  故整批改号为 0.38.0，内容与摘要以本次重算为准。
- **摘要**：见五份 `contracts.lock`（由 `contract_digest()` 计算，此处不复制）

---

## 0.37.0 — 核验码即学生身份：邮件提交记录列表

- **类型**：最小新增（一个新 GET 路径 + 两个响应 schema；无删除、无回填）
- **状态**：有效
- **背景**：邮件提交此前要求发件地址等于账号绑定邮箱；发错邮箱的邮件会被静默拒绝（学生挑战一直 `pending`、教师复核也看不到未关联行），形成黑盒。用户要求改为“核验码对应学生”。
- **变更**：
  - 机制（实现层）：收件端只认正文里的核验码，码对应的挑战所有者就是学生；发件地址不再参与归属，仅作为 `email_delivery` 评测的 sender 事实记录。
  - `openapi/b2.yaml` 新增 `GET /api/v1/email-verification/challenges?assignment_id=`（`listEmailVerificationChallenges`）：每次申请核验码即一条邮件提交记录，返回 `pending/received/rejected(reason)/expired`、申请/过期/确认时间与按题提交。
  - 新增 `EmailVerificationChallengeRecord` / `EmailVerificationChallengeRecordPage`。
- **动机**：学生能看见每一次邮件提交的结果与失败原因：申请即记录，收到后继续判定成功或失败原因，未收到则到期显示过期。

---

## 0.36.0 — 邮件核验码签发响应暴露收件邮箱地址

- **类型**：最小新增（一个必填响应字段；无删除、无回填）
- **状态**：有效
- **背景**：学生端「邮件提交」面板此前只写“发送到课程公布的收件邮箱”，而平台没有任何地方展示真实地址，学生无法完成邮件提交。
- **变更**：
  - `openapi/b2.yaml`：`EmailVerificationChallenge`（`POST /api/v1/email-verification/challenges` 的 201 响应）新增必填 `mailbox_address: string | null`，值为部署配置的收件邮箱（只含公开地址，不含凭据；未声明时为 `null`）。
- **动机**：学生用自己的邮箱发送的机制不变；平台只负责把收件地址与“附件在邮箱客户端添加”的步骤显示出来。教师端批改页的“来源：网页/邮件”标识读取既有 `SubmissionView.intake`，不涉及契约变更。

---

## 0.35.0 — 班级归属、用户筛选与学号补录绑定

- **类型**：最小新增（可选查询参数 + 可选响应字段 + 补录学号自动绑定）
- **状态**：有效
- **背景**：用户管理列表混杂大量历史停用账号且缺少所属注册班级、已绑定课程班级与状态/班级/关键词筛选；学生端 `/api/v1/me` 与注册响应在未挂课前缺少所属注册班级展示；管理员在更新用户时需支持补录 `student_number` 并自动绑定对应课程选课。
- **变更**：
  - `openapi/b4.yaml`：`GET /api/v1/users` 新增可选查询参数 `is_active`、`class_name`、`q`。
  - `UserSummary` 新增 `registered_classes` 与 `course_bindings`。
  - `PATCH /api/v1/users/{user_id}` 请求体新增可选 `student_number`。
  - `CurrentUser`（`GET /api/v1/me`）与 `POST /api/v1/auth/registrations` 响应新增 `registered_classes`。

---

---

## 0.34.0 — 通知按 campaign 读取与重试（`kind`）

- **类型**：P1 最小新增（两个可选查询参数 + 两个响应字段；无删除、无回填）
- **状态**：有效
- **背景**：提醒（`remind`）是**独立 campaign**，而读取与重试端点只认 `publication`：
  `GET /notifications`、`POST /notifications/retry` 都按 `kind='publication'` 定位 campaign，
  于是提醒的逐人投递证据在 API 上**不可读、不可重试**。教师页只能看到四个计数，
  无法回答"哪几个人没收到、为什么"——而这正是提醒这件事唯一要留下的证据。
  退回"取最新一条 campaign"也不行：两个 campaign 的受众不同，混在一起会把两份证据合并。
- **变更**：
  - `openapi/b4.yaml`：`GET /api/v1/courses/{course_id}/assignments/{assignment_id}/notifications`
    与 `POST .../notifications/retry` 新增可选查询参数 `kind`（`publication` 默认 | `reminder`）。
  - `AssignmentNotificationSummary` 新增必填 `notification_id` 与 `kind`：响应自报这是哪一份
    campaign，调用方不必靠"请求了什么"去推断。
- **语义**：
  - 默认值仍是 `publication`，既有调用方行为不变；旧 B4 忽略未知查询参数，
    此时响应里的 `kind` 仍为 `publication`，页面据此不会把公告的投递当成提醒的投递（版本漂移安全）。
  - 重试只作用于被点名的那一份 campaign 的 `failed` 行；跳过（未绑定账号 / 无邮箱 / 已停用）
    的行照旧不重试——重发不能造出账号或地址。
- **影响**：
  - B4：`campaign_for_teacher`/`notification_id_of`/`retry_failed` 接受 `kind`；两个端点透传；
    `_summary` 返回 `notification_id`/`kind`。
  - B1：读取投递时显式带 `kind=reminder`，用于在提醒浮窗里列出失败者与原因并提供重试。
  - B2/B3/B5：无影响（不涉及通知 campaign）。

## 0.33.0 — 作业可手动结束（`closed`）与「未完成学生」提醒

- **类型**：P3 最小新增（一个枚举值 + 两个端点；无字段删除、无数据回填）
- **状态**：有效
- **背景**：
  1. 作业发布时 `due_at` 是可选字段，而 `status` 只有 `open`/`archived`。**没有截止时间**的作业
     因此永远停在 `open`：没有任何计划任务会移动它，教师界面只能描述这个状态、不能改变它。
     页面设计明确要求「如果不设置结束，要有手动结束提示和对应 button」，因此需要一个真实的结束动作。
  2. 页面设计的「未完成」板块要求「邮件提醒 / 自动包括提示语 / 一键提醒」：已有的通知机制只在
     **发布时**向全课程名单广播一次，无法只提醒尚未提交的那部分学生，也没有第二次提醒的位置。
- **变更**：
  - `openapi/b3.yaml`：`AssignmentPublic.status` 与 `AssignmentInternal.status` 枚举扩为
    `[open, closed, archived]`；新增 `POST /api/v1/assignments/{assignment_id}/close`
    （`closeAssignment`，200 返回 `AssignmentPublic`，幂等，`archived` 时 409）。
  - `openapi/b4.yaml`：新增 `POST /api/v1/courses/{course_id}/assignments/{assignment_id}/notifications/remind`
    （`remindAssignmentStudents`）与 `AssignmentReminderRequest`（`title`、`due_at?`、
    `enrollment_ids` 1..500、`note?` ≤500），返回既有 `AssignmentNotificationSummary`。
- **语义**：
  - `closed` 是**提交准入**的变更，不是展示标记——B2 每次受理提交都向 B3 读取作业状态，只接受
    `open`，因此关闭作业会真正停止网页与邮件提交。`archived` 的含义不变。
  - 提醒是**独立 campaign**：发布公告每个作业一条（部分唯一索引 `WHERE kind='publication'`），
    提醒每次调用一条（教师可在不同时间再次提醒，各自保留投递证据）。收件人由调用方给出但与
    课程当前有效名单求交，越界即整体 422，绝不静默丢弃。固定提示语由 B4 模板生成，
    `note` 是唯一可传入的自由文本。
- **签名与数据**：
  - B3 迁移 `20261108_0011`（`ck_assignments_status` 放宽到三个值；无新列，`updated_at` 已记录变更）。
  - B4 迁移 `20261108_0011`（`assignment_notifications` 增 `kind`/`note`，`UNIQUE (assignment_id)`
    改为 `WHERE kind='publication'` 的部分唯一索引）。
- **受影响模块**：
  - **B3**：`domain/assignments.py` 新增 `close_assignment`，`infra/repositories.py` 新增写方法，
    `api/router.py` 新增端点，DTO 枚举同步，迁移 `20261108_0011`。
  - **B4**：`notifications.py` 新增 `materialise_reminder` 与 campaign `kind` 维度，
    `security/mailer.py` 新增 `send_assignment_reminder`（固定提示语），`api/courses.py` 新增端点，
    审计动作 `notification.reminded`，迁移 `20261108_0011`。
  - **B2**：**无需改动**——`AssignmentAudience.open` 只认 `status == "open"`，`closed` 已被拒绝。
  - **B1**：作业列表与批改界面增加「手动结束」，`closed` 与 `open` 一起参与状态筛选；
    批改界面「未完成」板块增加邮件提醒（只读提示语 + 可选补充语 + 一键提醒 + 真实计数）。
- **兼容性**：旧调用方若把 `status` 当两个值穷举，现在会看到第三个值；这是契约声明的枚举扩展，
  而非字段语义改变。提醒是纯新增端点，不影响既有通知读取与重试语义（它们仍只针对公告 campaign）。

---

## 0.32.0 — 课程→课序→班级→名单模型、课程级作业与作业发布通知

- **类型**：P2 模型重构（新增班级实体与班级/全课程名单端点；删除作业目标模型与目标校验端点；
  新增内部授权查询、作业通知端点；`CurrentUser` 增加本人 membership）
- **状态**：有效
- **背景**：CHG-0032 把“班级”当成课序：挂一个已注册班级就隐式新建一个课序，同一课序无法容纳多个
  班级；作业受众是教师手选的课序/学生列表。生产数据里 5 个课程只有 3 个课序、3 条作业中 2 条
  `b3.assignment_sections` 为 0 行（历史作业没有目标），教师详情/受众只能得到空名单；而 106/107
  名学生尚未注册账号，前端又只把“已绑定账号”的学生当作存在，于是界面显示“没有学生”。本轮按真实
  业务建立 课程→课序→班级→名单 四级关系，作业改为课程级规则，并为发布提供可核对的真实邮件通知。
- **变更**：
  - `openapi/b4.yaml`：新增 `ClassPublic`/`ClassCreate`/`ClassRename`、`RosterSummary`、
    `MyMembership`、`InternalUserAuthorization`、`AssignmentNotificationRequest`/`Summary`/`Delivery`；
    `SectionPublic` 增加 `class_count` 并删除 `class_name`（课序不再等同班级）；`EnrollmentPublic`
    增加 `course_id/class_id/class_name`；`CurrentUser` 增加 `memberships`；`RosterImportPreview` 增加
    `class_id`；名单导入 multipart 增加 `class_id`。
  - `openapi/b4.yaml` 路径：删除 `POST /courses/{course_id}/classes`（隐式新建课序）与
    `POST /internal/course-targets/validate`；新增 `GET/POST /sections/{section_id}/classes`、
    `PATCH/DELETE /classes/{class_id}`、`GET /classes/{class_id}/enrollments`、
    `GET /courses/{course_id}/enrollments`、`GET /courses/{course_id}/roster-summary`、
    `GET /courses/{course_id}/assignments/{assignment_id}/notifications`（+ `/retry`）、
    `POST /internal/assignment-notifications`、`GET /internal/users/{user_id}/authorization`。
    注册响应增加 `bound_course_count`/`identity_mismatch_count`。
  - `openapi/b3.yaml`：`AssignmentPublic` 删除 `section_ids`/`student_ids`，增加 `notification_state`；
    `CreateAssignment` 删除 `section_ids`/`student_ids`；`AssignmentInternal` 只保留课程/状态/题目顺序；
    `listAssignments` 删除 `section_id` 过滤；新增
    `POST /assignments/{assignment_id}/notifications`（幂等重排通知）。
  - `openapi/b2.yaml`：`createSubmission` 与 `EmailVerificationChallengeRequest` 描述改为“课程成员资格
    由 B4 权威判定、客户端 section 不被信任”；响应结构与请求字段不变（服务端改写为权威值）。
  - `openapi/common.yaml`、`openapi/b5.yaml`、`asyncapi/events.yaml`：版本同步。
  - 签名与数据：B4 迁移 `20261108_0010`（`b4.classes`、`enrollments.course_id/class_id`、
    同课程同学生部分唯一索引、通知两张表、存量 section→class 回填）；B3 迁移 `20261108_0009`
    （删除作业目标表、赋值 `notification_state`）；B2 无 schema 变更。
- **受影响模块**：
  - **B4**：课程/课序/班级维护、名单导入按班级、注册/导入双向绑定与冲突提示、`/me` memberships、
    内部授权查询、作业通知投递（真实 SMTP）与发送进程。
  - **B3**：作业改为课程级、删目标校验、学生读取按 B4 权威归属、发布后通知编排。
  - **B2**：提交/邮件/成绩按 B4 权威归属判定，客户端 section 不再可信。
  - **B1**：作业创建/详情、名单页与导入、学生本人课程/课序/班级展示与课程切换。
- **兼容性**：有意破坏性变更。作业创建/响应删除目标字段；`/courses/{id}/classes` 与目标校验端点删除；
  班级成为独立实体。不保留别名、双写或降级路径。
- **验证**：静态检查 + CI verify + 自动部署 + 线上验收（见交付报告）。
- **摘要**：见五份 `contracts.lock`（按 `MAIN/contracts` 逐文件字节计算，工具生成）。

## 0.31.0 — 作业目标模型、assignment_id 全链路与多题 .txt 网页/邮件提交（CHG-0032）

- **类型**：P2 语义扩展 + 少量字段删除（多课序/指定学生目标模型、提交与成绩强制 `assignment_id`、
  邮件核验码改为作业维度、`email_delivery` 的附件模板删除）
- **状态**：有效
- **背景**：作业此前只能挂到单个课序，且 B2 的提交/成绩/幂等完全没有 `assignment_id`：同一题目
  版本用于两个作业时，提交、状态与成绩会互相串联；教师无法看到一个作业按「未交/部分提交/
  全部提交/评测中/失败」的准确分布，也无法逐学生逐题查看答案。学生端只有单题提交页，没有作业
  维度多题工作区，邮件也只能靠部署期固定目标或匹配规则表把整封邮件绑到一个题目版本。本轮把
  「作业」变成提交、邮件、成绩与 UI 的显式一等对象。
- **变更**：
  - `schemas/submission-envelope.schema.json`：`assignment_id` 必填；`files` 改为 1..1 且路径必须是
    单段 `.txt`（作业内第 N 题 = `N.txt`）。
  - `schemas/evaluation-package.schema.json`：`execution.email` 删除 `required_attachment_template`
    （附件映射由作业题号统一决定；`attachment` 检查语义改为"该题有映射答案文件"）。
  - `openapi/b2.yaml`：`SubmissionView`/`GradeRow` 增加 `assignment_id`（历史行为 null）；`listGrades`
    与 `grades/export` 增加 `assignment_id` 过滤；提交信封与文件端点描述更新（学生可读本人答案）；
    邮件核验码请求改为 `{course_id, section_id, assignment_id}`、响应增加 `assignment_id`、状态响应
    `submission_id` 改为按题 `submissions[]` 并新增 `email_body_missing_field`/`email_body_mismatch`/
    `attachment_mapping_invalid` 原因码；隔离复核 `complete` 请求改为 `assignment_id` 并按 `<n>.txt`
    映射逐题创建提交；隔离原因码词表补齐邮件核验相关取值。
  - `openapi/b3.yaml`：`AssignmentPublic` 的 `section_id` 改为 `section_ids`，新增 `student_ids`
    （空 = 所选课序全体）、`question_version_ids` 顺序即作业顺序；创建请求改为
    `{course_id, section_ids, student_ids?, title, due_at?, question_version_ids}`；新增 internal
    `getInternalAssignment`（`GET /api/v1/assignment-audiences/{assignment_id}`，serviceToken）。
    `ExecutionEmail` 删除附件模板。
  - `openapi/b4.yaml`：新增 internal `validateCourseTargets`
    （`POST /api/v1/internal/course-targets/validate`，serviceToken），供 B3 在创建作业时校验目标
    课序/学生；新增 `CourseTargetValidationRequest`/`CourseTargetValidation`。
  - `openapi/common.yaml`、`openapi/b5.yaml`、`asyncapi/events.yaml`：版本同步；
    `submission.accepted` 示例与说明加入可选 `assignment_id`（旧 outbox 事件仍必须可投递）。
  - 签名与数据：B2 迁移 `20261107_0021`（`submissions.assignment_id`）、`20261107_0022`
    （作业维度邮件核验/验证/按题映射表与 checkpoint 约束）；B3 迁移 `20261107_0008`
    （`assignments` 删除 `section_id`，新增 `assignment_sections`/`assignment_students`）。
    历史提交保留 `assignment_id = NULL`，**不回填、不猜测**，也不进入作业级过滤。
- **受影响模块**：
  - **B3**：多课序/指定学生目标模型与校验（B4 internal）、读授权、列表分页修复、internal 作业 audience。
  - **B4**：内部目标校验端点（只读，无迁移）。
  - **B2**：`assignment_id` 贯通接收/持久化/幂等/事件/成绩/提交视图/文件读授权；多题 `.txt` 邮件
    收件（核验码绑作业、正文格式、按题映射、幂等 resume、可解释隔离、人工隔离复核按题创建）；
    `email_delivery` 投递核验改为映射存在；删除固定目标/匹配规则路径。
  - **B1**：作业工作区（多题、粘贴/.txt 上传、草稿 v2、逐题状态、邮件格式与映射展示）与教师作业
    详情（汇总计数、逐人逐题矩阵、查看答案）；作业创建支持多课序与指定学生；删除单题提交页。
- **兼容性**：故意的破坏性变更：提交信封新增必填字段、作业创建/响应字段改名、邮件核验码请求
  字段替换、`email_delivery` 附件模板删除。没有别名、双写或兼容层。唯一的历史数据例外是
  `assignment_id = NULL` 的旧提交（保留、可评测、不属于任何作业）。
- **验证**：远端 CI 与隔离 Linux/真实 PostgreSQL 验收（见 `MAIN/docs/architecture/assignment-workflow.md`
  §9）；本地不运行项目测试/数据库。
- **摘要**：见五份 `contracts.lock`（按 `MAIN/contracts` 逐文件字节计算，工具生成）。

---

## 0.30.0 — Unix 作业评测：显式执行声明、邮件核验、SSH 练习环境、文件与分段评分（CHG-0031）

- **类型**：P2 语义扩展（新增可选字段 + 2 个学生端点 + 1 个 internal 只读端点；无字段删除、无别名、无双写）
- **状态**：有效
- **背景**：「示例题目」课程的 Unix 作业需要按题面真实判定，而不是靠人工核验或一个 `true` 答案：
  第 1 题必须基于真实收到的邮件、第 2 题必须真实 SSH 登录退出、第 6 题必须直接检查 vi 修改后的文件内容与
  权限位、第 7–9 题必须一次运行后按固定分隔行分段评分。此前：参考答案 `true`、SSH 无练习环境、
  fixture 只有摘要没有字节交付通道、每个用例各跑一次整份参考答案。行为不能靠题目标题/标签/路径暗中切换，
  因此把「怎么产生用例结果」提升为 package 与题目版本的显式声明。
- **变更**：
  - `evaluation-package.schema.json`：新增可选 `execution`（`mode ∈ {per_case, single_run, ssh_session,
    email_delivery}`，以及 `segment_delimiter`、`email{attempt,subject_template,required_attachment_template}`、
    `ssh{host,port,username,password,login_timeout_seconds,session_timeout_seconds}`）；`tests[]` 新增可选
    `segment`、`file_checks[{path,content_sha256,mode}]`、`ssh_check`、`email_check`。缺省（不输出该字段）即
    既有 `per_case` 行为，旧内容重新编译的 package 字节与摘要不变。
  - `evaluation-report.schema.json`：`case_evidence[]` 新增可选 `segment`；`case_artifacts` 新增可选
    `file_checks`（期望/实际摘要与权限位、是否匹配）；顶层新增 `execution{mode,invocation_count,evidence_count}`
    （如实区分沙箱启动次数与用例证据数）；`security_conclusion.status` 增加 `not_applicable`
    （仅 `email_delivery`：不执行代码，静态/安全检查不适用，与「未检查」区分）。
  - `openapi/common.yaml`：新增 `ExecutionMode` 枚举；版本同步。
  - `openapi/b3.yaml`：`QuestionVersionPublic` 新增 `execution_mode`（只暴露模式，不暴露口令等受保护配置）；
    `QuestionDraftInput` 新增可选 `execution`（省略保持、显式 `null` 清回 `per_case`）；`QuestionDraftContent`
    新增必填 `execution`（编辑回环）；`TestCaseInput` 新增 `segment`、`file_checks`、`ssh_check`、`email_check`；
    新增 schema `ExecutionManifest`、`ExecutionEmail`、`ExecutionSsh`、`FileCheckInput`、
    `FixtureContentBundle`、`FixtureContentItem`；新增 internal `getVersionFixtureContents`
    （`GET /api/v1/question-versions/{question_version_id}/fixture-contents?mount=input`，
    `serviceToken` only，单文件 ≤1 MiB、总量 ≤4 MiB，超限 413 不截断；`expected_output` 字节仍无读取端点）。
  - `openapi/b2.yaml`：新增 `createEmailVerificationChallenge`
    （`POST /api/v1/email-verification/challenges`，学生，返回一次性核验码，服务端只存摘要，30 分钟有效）与
    `getEmailVerificationChallengeStatus`（`GET /api/v1/email-verification/challenges/{challenge_id}`，
    `pending/received/rejected(reason_code)/expired`，区分「邮件没到」「被拒」「收件依赖不可用」）；
    新增 schema `EmailVerificationChallengeRequest`、`EmailVerificationChallenge`、
    `EmailVerificationChallengeStatus`。
  - 变更文件：六个 `info.version`（b2/b3/b4/b5/common + asyncapi）、两个 JSON schema、三份 OpenAPI、
    五份 `contracts.lock`、五份 `module.yaml`、四个 `plugin.py` 描述符；B2 新增迁移 head `20261107_0020`，
    B3 新增迁移 head `20261107_0007`。
- **受影响模块**：
  - **B3**：`execution_manifest`/`test_cases.execution` 存储与迁移、写路径校验、编译输出、内容摘要兼容、
    fixture 字节 internal 端点、公开 DTO 的 `execution_mode`。
  - **B2**：runner 批量执行（一次运行多次评分/文件状态/SSH 会话）、fixture 物化、编排模式分支与计数、
    参考解答验证同链、邮件核验码与 IMAP 收件绑定、投递核验。
  - **B1**：作者界面显示与编辑执行声明（模式、分隔行、attempt、SSH 练习账号、用例 segment/file_checks）；
    学生端可获取/查询邮件核验码。
  - **B4/B5**：无行为改动，仅跟随版本与锁摘要。
- **兼容性**：新字段全部可选；缺省语义使旧 package/旧版本/旧报告继续合法。新增 operation 只增不改。
  已发布版本的 `content_digest` 与 `package_digest` 不因本次变更而改变（B3 编译只在非缺省声明时输出新字段）。
- **验证**：由远端 CI 与隔离 Linux 环境执行（契约 schema 校验、模块接口与 Linux nsjail 集成测试）；
  本轮本机不运行项目测试或构建。摘要见五份 `contracts.lock`（按 `MAIN/contracts` 逐文件字节计算）。

## 0.29.0 — 题库列表的题干片段检索（CHG-0030）

- **类型**：P1 向后兼容（只加一个可选查询参数，无新 operation、无新 schema）
- **状态**：有效
- **背景**：题库首页的「搜索题干」原本只在**已加载的那一页**里做客户端包含匹配。教师在
  只加载了 1 道题的情况下搜任意片段都搜不到，看起来像"必须从头完整匹配"。真正需要的是一次
  **片段检索**：输入题干里的任意一小段，都能找到那道题。
- **变更**：`listQuestions`（`GET /api/v1/questions`）新增可选参数
  `q`（string，1..200 字符）：对**标题与题干**做大小写不敏感的**子串**匹配；
  `%`、`_` 与转义反斜杠按字面匹配（LIKE 通配符被转义），输入百分号不会放大结果；
  缺省或空白表示"不搜索"。它与其它的筛选（`course_id`、`published_only`、`tags`、
  `language`）是**与**关系。
- **变更文件**：`openapi/b3.yaml`（一个参数 + `info.version`），六处 `info.version`，
  五个 `contracts.lock` 与五个 `module.yaml`、四个 `plugin.py` 描述符同步到 `0.29.0`。
- **受影响的模块**：
  - **B3**：`domain/catalog.list_questions` 与 `infra/repositories.list_questions` 支持
    `query`；路由层做长度校验（超长 422，空白视为未传）。
  - **B1**：题干搜索框改为**实时**（250ms 防抖）把 `q` 随请求发给服务端，仍与课程/发布
    状态/标签组合生效；课程下拉的首项文案改为「全部课程」。
  - **B2/B4/B5**：只跟着版本号变。

## 0.28.0 — 题库删除草稿与批量删除/批量发布（CHG-0029）

- **级别**：P1 增补（新增 2 个 operation 与 3 个 schema）
- **状态**：已生效
- **动机**：题库此前**没有任何删除入口**：`archive` 只接受已发布版本，草稿只能永远留在库里。
  一次误操作生成十来道草稿就无法收拾；批量整理（一次删多道、或把已校验的一批草稿一起发布）
  也只能逐行点。这两件事在题库规模上来以后是日常操作，不是边角需求。
- **新增 operation**：
  - `deleteQuestionVersion`（`DELETE /api/v1/question-versions/{question_version_id}`）：只删草稿；
    已发布/已归档 409（其内容是一次次证据的来源）、被作业引用的草稿 409、题目已软删 404；
    删掉最后一条版本时把**题目本身软删**（`deleted_at` + `archived`），每次公开读取都过滤它，
    于是题目从题库消失，而事件与统计引用过的行不动。
  - `runQuestionVersionBatchOperation`（`POST /api/v1/question-versions/batch-operations`）：
    `operation = delete | publish` + `question_version_ids`（1..100、`uniqueItems`）。逐项独立事务、
    独立结论；发布复用单条发布的同一道门禁（存证 + 摘要一致），删除复用同一套拒绝规则——
    **批量是循环，不是特权**。
- **新增 schema**：`QuestionVersionBatchInput`、`QuestionVersionBatchResult`、
  `QuestionVersionBatchOutcome`（`status` ∈ {applied, failed}，`error_code` ∈
  {not_found, forbidden, conflict, unprocessable, internal}，`null` 当且仅当 applied）。
- **变更文件**：`openapi/b3.yaml`（2 条路径 + 3 个 schema）、六份 `info.version`、
  五份 `contracts.lock` 与模块清单同步到 `0.28.0`。
- **受影响模块**：
  - **B3**：`domain/versions.py` 的 `delete_version` 增加"被作业引用"与"题目软删"两段，
    新增 `run_batch_operation`/`BatchOutcome`；仓库层新增 `mark_question_deleted`；
    路由新增两个 handler；无迁移（`questions.deleted_at` 自 0002 起就存在）。
  - **B1**：题库列表新增勾选列、批量操作条（批量发布/批量删除/取消选择），「发布」后面新增
    红色垃圾桶删除按钮（仅草稿行可用）；题目详情「编辑草稿」后新增「删除草稿」；删除前确认框。
  - **B2/B4/B5**：无行为改动，仅锁与版本同步。
- **是否破坏兼容**：否（只新增 operation 与 schema；既有路径与字段不变）。
- **验证**：B1 `pnpm typecheck`/`lint`/`api:check` 与 513 个用例通过；B3 新增 pytest
  （删除草稿→软删题目、批量逐项结论、批量发布仍受存证门禁）需 PostgreSQL，本机未运行。
- **摘要**：见五份 `contracts.lock`（按 `MAIN/contracts` 逐文件字节计算）。
- **回滚方式**：还原契约与版本、移除 B1 的两个入口与 B3 的两个 operation，
  重跑 relock，版本回到 `0.27.0`。

---

## 0.1.0 — 初始化基线（baseline）

- **级别**：baseline（契约首次建立，尚无任何模块实现）
- **状态**：当前生效
- **摘要**：见 `contracts.lock`（由检查工具计算，不在此处复制以避免漂移）
- **内容**：
  - `openapi/common.yaml`：通用约定（ProblemDetails、UUID/时间/摘要/语言/角色/游标页、公共参数与公共错误响应）。
  - `openapi/b2.yaml`：提交接收、评测运行与 SSE 进度、报告、成绩查询与导出。
  - `openapi/b3.yaml`：题目、不可变版本与发布/归档、内部 evaluation package、assignment、去标识化统计。
  - `openapi/b4.yaml`：认证与 JWKS、用户、课程与课序、选课编辑、名单导入（上传/预览/列映射/确认）、审计、运行期模块注册表。
  - `asyncapi/events.yaml`：七个事件 channel + send/receive operation + payload 示例。
  - `schemas/`：语言枚举、提交信封、评测包、评测报告、名单导入件、事件信封、模块清单。
  - `examples/`：五份示例载荷，且**每份都必须通过其归属 schema 的实例校验**。

### 0.1.0 基线修订说明（初始化阶段内的一次收敛）

初始化阶段内在**尚无任何模块实现**的前提下，对初始占位契约做了一次收敛。这不是"改需求"，而是把语义空洞的占位符补成可据以并行开发的结构。列在此处以保证可审计：

| 契约 | 初始状态 | 收敛后 | 原因 |
|---|---|---|---|
| `openapi/*.yaml` | 仅路径与 operationId，无参数、无请求体、无响应 schema、无错误响应 | 全部补全：参数引用、请求体 schema、响应 schema、`401/403/404/409/413/422/429/503` 引用公共 ProblemDetails | 模块开发者无法据占位契约实现，必然各自发明字段，导致集成期冲突 |
| `openapi/common.yaml` | 只有 `ProblemDetails` | 增加 UUID / Timestamp / Sha256 / Language / Role / CourseScope / CursorPage、公共参数、十种公共错误响应 | 消除每个模块重复定义基础类型 |
| `evaluation-package.schema.json` | `adapter` 为字符串枚举；`tests` 为 `array<object>`；`security_policy` 为无约束 `object` | `adapter` 改为结构化对象（含比较策略、fixture、callable 入口）；`tests` 逐字段定义；`security_policy` 定义常量与数值上限 | 这是 B2↔B3 **最高风险耦合点**：B2 的 runner 核心依赖该结构，不能靠口头约定 |
| `evaluation-report.schema.json` | 只有 `score`/`details`/`result_digest` | 增加 `state`、`overall`、`static_findings`、`security_conclusion`（三态）、`case_evidence`（含固定失败类别枚举）、`binding`（五元摘要）、`total_check`（合计校验） | 落实 ADR-0005 的可解释性与可重放性；`rejected`/`failed` 与低分必须可区分 |
| `roster-import.schema.json` | 三个字段 | 增加 `size_bytes`、`uploaded_at` 与目标字段说明 | 说明"解析不猜测、确认前零写入"的边界 |
| `asyncapi/events.yaml` | 只有 channel address，无 messages、无 operation | 补齐 channel messages、send/receive operation、payload `$ref` 与示例；补充每个事件的语义说明 | 消费者无法据占位契约实现去重与幂等 |
| `schemas/language.schema.json` | 不存在 | 新增：`python` \| `bash` | 落地 `RQ-B-0-10`：语言必须是受控枚举，不能是自由字符串 |
| `examples/` | 1 份（事件） | 5 份（事件、提交信封、评测包、评测报告、名单导入件），并纳入**实例校验**门禁 | 示例可静默漂移；现在是自动化门禁的一部分 |
| `openapi/b2.yaml` 的 SSE 响应 | 只有一句描述 | 新增 `EvaluationStreamFrame` schema，把 `progress`/`completed`/`rejected`/`failed` 四种帧、单调 `sequence`、`terminal_reason` 枚举写进契约 | B1 的终态呈现依赖该通道；`rejected` 无对应领域事件，需在契约层说清楚，否则四组人对"被拒如何到达前端"的理解会不一致 |
| `openapi/b2.yaml` 的状态迁移 | 只在 `srs.md`/`models.md` 用文字与图描述 | 新增 `SubmissionTransitions` schema，把**允许的迁移穷举**写入契约 | B2 提出疑问：静态高危阻断会走 `validated → rejected` 的**短路**，需要明确这是合法的。契约现已成为该问题的权威答案 |

**受影响模块**：B1、B2、B3、B4（四份 `contracts.lock` 同步更新为 `0.1.0` + 新摘要）。
**破坏兼容**：不适用（此前无实现）。
**回滚方式**：回退本批次提交并重算摘要与四份锁。

---

## 0.2.0 — 补全鉴权声明（CHG-0006）

- **级别**：P2 语义
- **状态**：已生效
- **动机**：`governance.md` 强制 Bearer 鉴权，但契约里**没有任何 `securitySchemes`**，且 43 个
  operation 中 42 个没有 `security`。后果是真实的：契约消费方无法区分受保护与公开端点；
  B2 → B3 的服务间凭据形状（完整 `Authorization` header，含 `Bearer ` 前缀）在契约里无处可查，
  而这一条已经实际导致整条评测链在取题包阶段 401 断掉（表现为 `infrastructure_error`）。
- **变更文件**：
  - `openapi/common.yaml`：新增 `securitySchemes.bearerAuth`（http/bearer/JWT）与
    `securitySchemes.serviceToken`；版本 0.1.0 → 0.2.0
  - `openapi/b2.yaml` / `openapi/b3.yaml` / `openapi/b4.yaml`：各自新增**文档级默认**
    `security: [{bearerAuth: []}]`；`b4.createSession`、`b4.refreshSession` 声明 `security: []`；
    `b3.uploadVersionFixture`、`b3.getEvaluationPackage` 声明 `security: [{serviceToken: []}]`；
    版本同步 0.2.0
  - `asyncapi/events.yaml`：版本同步 0.2.0（内容未变，仅为保持"所有文件同版本"的规则）
- **受影响模块与需要做的改动**：
  - B1：重新生成 API 类型（类型会带上鉴权元数据）；运行时行为不变
  - B2：无代码改动；运维侧确认 `B2_B3_AUTHORIZATION` 含 `Bearer ` 前缀
  - B3 / B4：无代码改动（实现本就在要求相应凭据）
- **是否破坏兼容**：否。补记既有事实，无请求/响应结构变化；MINOR 升版
- **迁移方式**：一次性切换，无兼容层
- **验证**：`python -m autograder_host.checks` 三条门禁；另附匿名调用实测（受保护端点 401、
  公开端点 200）
- **摘要**：由检查工具计算后写入四份 `contracts.lock`，不在此复制
- **回滚方式**：回退本批次并重新运行 `scripts/relock_contracts.py`；不得只回滚一部分

**详细裁决**：[changes/CHG-0006-auth-declarations.md](../docs/contracts/changes/CHG-0006-auth-declarations.md)

---

## 0.2.0（同批次续）— 补全响应 schema：`listAssignments` / `listEnrollments`（CHG-0007）

- **级别**：P2 语义 + P1 增补（`student_id` 为纯新增字段）
- **状态**：已生效
- **动机**：审计发现 10 个 operation 的 `200` 只有一句 `description`、没有 schema。两条真实后果：
  ① 客户端只能对这几张表做"动态键"渲染；② B1 的"谁还没交"**做不出来**——名单端点不返回任何
  用户 id，而 B2 的成绩行按数据所有权只认平台用户 id（B2 的 `student_number` 永远是 null，这是
  正确的），两端没有可用连接键。B1 实现者按规程停下上报，未自行替代。
- **变更文件**：
  - `openapi/b3.yaml`：新增 `AssignmentPublic`（`status` 为 `open|archived`），接到 `listAssignments` 的 `200`
  - `openapi/b4.yaml`：新增 `EnrollmentPublic`，接到 `listEnrollments` 的 `200`；**新增 `student_id`
    （可空）**，来源 `b4.enrollments.user_id`（该列 `nullable=True`）
- **受影响模块与需要做的改动**：
  - **B4 需要一处实现改动**：`list_enrollments` 响应项加入 `student_id`（字段已在库中，无迁移）
  - B3 无代码改动（`AssignmentPublic` 已与契约一致）
  - B1 重新生成 API 类型；`C1 作业中心`、`C3 谁还没交` 依赖本变更
  - **B2 无改动，且不得**为连接而给成绩行填 `student_number`
- **是否破坏兼容**：否（新增字段；此前无 schema 被替换）
- **迁移方式**：一次性切换
- **验证**：三条门禁；并用**契约自己的 schema 校验线上真实响应**（4/4 通过，见 CHG 文件 §5）
- **摘要**：由检查工具计算后写入四份 `contracts.lock`
- **回滚方式**：回退本批次并重新运行 `scripts/relock_contracts.py`；不得只回退 `student_id`
- **未包含**：另有 8 个 operation 仍无响应 schema，已在 CHG 文件 §7 逐条列出，避免被当成已完成

**详细裁决**：[changes/CHG-0007-response-schemas.md](../docs/contracts/changes/CHG-0007-response-schemas.md)

---

## 0.3.0 — B3 写路径补全与参考解答验证存证（CHG-0008）

- **级别**：P1 增补（`tags`、`as_new_version`）+ P2 语义（`publish` 新增存证前置）
- **状态**：已生效
- **动机**：三处都是"契约没写 → 能力不可达"：
  ① `tags` 在 `b3` 列、B3 DTO、`QuestionPublic` 里都有，**唯独 `QuestionDraftInput` 没有**，
  而它是 `additionalProperties: false` 的 → 读路径声明了一个结构上不可能产生的值，库里 106 道题
  标签全空且无人能设置；
  ② `as_new_version` 早已实现（`B3/.../api/router.py`）却未声明，而契约 summary 又写着"改已发布
  版本返回 409"，**契约与实现对同一行为的描述相反**，生成的客户端无法调用；
  ③ **没有任何机制检查参考答案真的能产出期望输出** —— 全平台唯一知道这件事的
  `MAIN/scripts/verify_question_bank.py` 跑完不留痕迹，于是"参考答案从没跑过、或跑过后内容被改过"
  的题目可以正常发布并到达学生。
- **变更文件**：
  - `openapi/b3.yaml`：`QuestionDraftInput` 新增 `tags`；`updateQuestionDraft` 声明 `as_new_version`
    并补 `200` 响应 schema；新增 `POST .../attestations`（`tags: [internal]` + `serviceToken`）
    与 `ReferenceAttestationInput`/`ReferenceAttestationPublic`；`publish` 描述新增存证前置
  - 五个契约文件同步 0.3.0
- **受影响模块与需要做的改动**：
  - **B3**：`tags` 写入与校验；存证表 + 端点 + `publish` 前置；`RQ-B-3-30` 验收 5 的分页与实测
  - **MAIN**：题库脚本新增"产出存证"能力；导入时写入存证
  - B1 重新生成类型；B2 无改动（已发布的 103 个版本不受影响，新题目须先过校验器）
- **是否破坏兼容**：`publish` **有意**变严——没有存证的版本将无法发布。这是本变更的目的：
  "参考答案跑过"从此是发布条件，而不是一句期望。**不提供先发布后补存证的路径。**
- **迁移方式**：一次性切换，无兼容层、无跳过开关
- **验证**：严格 YAML 门禁拦下过一次重复键；版本同步门禁两次拦下"锁/清单落后于契约"；
  三条门禁在 0.3.0 下全绿。**0.3.0 新增字段的线上 schema 校验尚未执行**（待 B3 实现落地），
  不得写成已通过
- **摘要**：由检查工具计算后写入四份 `contracts.lock`
- **回滚方式**：回退本批次并重新运行 `scripts/relock_contracts.py`；不得只回退 `publish` 前置而保留端点

**详细裁决**：[changes/CHG-0008-b3-write-path-and-attestation.md](../docs/contracts/changes/CHG-0008-b3-write-path-and-attestation.md)

---

## 0.4.0 — 模块数量开放（CHG-0009）

- **级别**：P2 语义（纯放宽）
- **状态**：已生效
- **依据**：[ADR-0013](../docs/adr/ADR-0013-open-module-count.md)
- **动机**：PRD §8.6 把"新增一个遵守规范的模块、无需修改 MAIN 代码即可装载"写成可测判据，但
  `manifest.schema.json` 的 `module.pattern` 是 `^B[1-4]$`，**第五个模块在契约层就被拒**；
  同一 pattern 还被复制到 B4 的 `registry.py` 与 `api/modules.py`；`MAIN/pyproject.toml` 又硬依赖
  三个业务模块（没有那三个目录，MAIN 连 venv 都装不出来）。更糟的是**治理门禁**里模块列表是字面量
  `("B1","B2","B3","B4")`（3 处），而契约/路由校验用 `glob("B*/module.yaml")` —— 新模块会被装载
  却**逃过治理**，静默比拒绝危险。
- **变更文件**：
  - `manifest.schema.json`：`module.pattern` → `^B[0-9]{1,3}$`；`database.schema` 由枚举改为
    `pattern: ^(none|b[0-9]{1,3})$`；加 `$comment` 指向 ADR-0013，防止被改回去
  - 五个契约文件同步 0.4.0
- **受影响模块与需要做的改动**：
  - MAIN：`checks.py` 的 3 处字面量改为 `discovered_modules()`；`pyproject.toml` 打包分层；
    host 装载期校验 `module.yaml` 并对同名 entry point 响亮失败
  - B4：`MODULE_PATTERN` 与契约对齐（不得自造第二份口径）
  - B1/B2/B3：无代码改动；锁与 manifest 版本同步
- **是否破坏兼容**：否（纯放宽，现有四个清单仍满足新 pattern）
- **迁移方式**：一次性切换
- **验证**：门禁覆盖摘要/版本一致性；`discovered_modules()` 与 `module_schema_owners()` 与原先
  字面量等价（已实测）。**"新增合成模块同时被装载与被治理"尚未验证**，属独立工作项，不得写成已通过
- **摘要**：由检查工具计算后写入四份 `contracts.lock`
- **回滚方式**：回退本批次并重新运行 `scripts/relock_contracts.py`；同时需把 ADR-0013 状态改为"拒绝"

**详细裁决**：[changes/CHG-0009-open-module-count.md](../docs/contracts/changes/CHG-0009-open-module-count.md)

---

## 0.5.0 — 新增 B5：平台一致性审计模块（CHG-0010）

- **级别**：P1 增补
- **状态**：已生效
- **依据**：[ADR-0013](../docs/adr/ADR-0013-open-module-count.md)、PRD §8.6
- **动机**：PRD §8.6 把"新增一个遵守规范的模块，无需修改 MAIN 代码即可装载"写成可测判据，但在 B5
  之前**它没有任何证据**：四个模块都是与 MAIN 同步长出来的。要证明规范够用，只能**在规范冻结之后
  照着规范写一个新模块**。审计另发现三处硬编码把这条路封死（`^B[1-4]$` 三处、MAIN 核心依赖含业务
  模块、治理门禁模块列表是字面量），ADR-0013 已逐条处置，B5 是该 ADR 的**验收物**。
- **变更文件**：
  - 新增 `openapi/b5.yaml`：`GET /api/v1/platform/conformance` + `ConformanceReport` schema
  - 版本同步 0.5.0（五个契约文件、四份锁、五个 module.yaml、三个描述符）
- **受影响模块与需要做的改动**：
  - **B5**（新）：完整实现并遵守文档治理规范；提供 capability 且**声明对既有能力的依赖**，
    以验证 capability DAG 的真实排序
  - MAIN：契约与锁；B1–B4 仅版本号同步
- **是否破坏兼容**：否（纯增补）
- **迁移方式**：一次性切换
- **验证**：门禁覆盖版本/摘要一致性。**B5 落地的四项验证尚未完成**（发现式治理纳入第五个模块、
  `module_schema_owners()` 不包含 B5、host 装载五个模块、以及一个必定失败的负例），
  未完成前不得声称 PRD §8.6 已被证明
- **摘要**：由检查工具计算后写入四份 `contracts.lock`
- **回滚方式**：删除 `b5.yaml` 与 `B5/` 并重锁；回滚须同时修改 PRD §8.6，不能只删代码

**详细裁决**：[changes/CHG-0010-b5-conformance-module.md](../docs/contracts/changes/CHG-0010-b5-conformance-module.md)

---

## 0.6.0 — 落地 RQ-T-10/20：出题辅助与评语轨的对外接口（CHG-0011）

- **级别**：P1 增补
- **状态**：已生效
- **依据**：[ADR-0009](../docs/adr/ADR-0009-ai-assistance-two-track.md)、`rq-catalog.md` §5B
- **动机**：ADR-0009 已把 AI 能力的边界裁决清楚、§5B 已定义 `RQ-T-10/20` 的验收标准，但
  **契约里没有任何端点**，两个模块都无法开工。若各自先实现再补契约，就会重演 `as_new_version`
  那类"实现先行、声明缺失"——而那一处已经导致契约对同一行为的描述与实现相反。
- **变更文件**：
  - `openapi/b2.yaml`：`GET`/`POST /api/v1/evaluation-runs/{id}/commentary` +
    `EvaluationCommentary`、`CommentaryProvenance`
  - `openapi/b3.yaml`：`POST /api/v1/questions/{id}/authoring-assistance` +
    `AuthoringAssistanceRequest`、`AuthoringAssistance`、`AuthoringProvenance`
  - 五个契约文件同步 0.6.0
- **受影响模块与需要做的改动**：
  - B2 实现评语轨（白名单输入、provenance、默认关闭）；B3 实现出题辅助（枚举 topic、响应无受保护字段）
  - B1 展示并**原样显示 `disclaimers`**；未配置时显示"未启用"而非错误
- **是否破坏兼容**：否（两个端点均新增，且落在既有路由前缀下，`module.yaml` 无需改动）
- **迁移方式**：一次性切换
- **验证**：门禁覆盖版本/摘要一致性。**四项实现侧验证尚未完成**（白名单结构性证据、
  删除评语后重放分数不变、默认关闭且无出网调用、建议不改题），未完成前不得声称已通过
- **摘要**：由检查工具计算后写入五份 `contracts.lock`
- **回滚方式**：删除端点与 schema 并重锁；回滚须同时把 ADR-0009 改为"拒绝"并撤销 §5B

**详细裁决**：[changes/CHG-0011-ai-assistance-endpoints.md](../docs/contracts/changes/CHG-0011-ai-assistance-endpoints.md)

---

## 0.7.0 — 逐用例证据补全：资源实测、文件证据、确定性解释（CHG-0012）

- **级别**：P1 增补
- **状态**：已生效
- **依据**：ADR-0005（可解释/可重放）、ADR-0010（隔离可证明）
- **动机**：证据链断在半路，三处：① 逐用例资源使用从未落证据，于是 1 vCPU / 512 MB 只是**限额声明**
  而账本没有实测值（ADR-0010 决策 3 要求回读 cgroup 峰值，但 `case_evidence` 没有字段可放）；
  ② B2 的 `FixtureOutcome` 已带 expected/actual 摘要，`build_evidence` **只拿它挑一段文本**，
  摘要不进证据/报告 —— 于是 `RQ-B-0-30` 验收 2「被修改文件清单与内容摘要」**四个模块无人实现**；
  ③ 报告没有面向人的解释字段（ADR-0005 的后果节点本就允许结构化规则说明文本）。
- **变更文件**：`schemas/evaluation-report.schema.json` —— `case_evidence.items` 新增
  `resource` / `artifacts` / `explanation`（均可空）+ `$defs` 中的 `case_resource` /
  `case_artifacts` / `file_change_list`；六个契约文件同步 0.7.0
- **受影响模块**：B2 实现（回读 cgroup、落摘要与文件变更清单、规则式解释）；B1 呈现；
  MAIN 契约与五份锁
- **是否破坏兼容**：否（字段可选，既有报告仍合法）
- **迁移方式**：一次性切换
- **验证**：schema 自检通过；**带新字段的报告实例通过校验**；并实测
  **在 `case_evidence` 里插入模型输出字段会被 schema 拒绝** —— 即"模型输出进不了报告"是结构性的
- **未完成**：实现侧验证（真实 cgroup 峰值落库、文件清单出现在报告、解释同输入同输出）
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：删字段并重锁；回滚须同步修改 ADR-0010 与 `rq-catalog.md`

**详细裁决**：[changes/CHG-0012-per-case-evidence.md](../docs/contracts/changes/CHG-0012-per-case-evidence.md)

---

## 0.8.0 — B3 质量能力的出口（CHG-0013）

- **级别**：P1 增补
- **状态**：已生效
- **动机**：B3 上一批实现了五项题库质量能力，其中三项**没有可用出口**，对教师不可见——功能存在
  而无法使用，交付上等同于没做。B3 按规程停下上报，没有自行加未声明的参数或字段。
  ① 比较策略诊断（4 条确定性规则）无读取端点；
  ② 修订闭环已落库 `revision_diff`/修订原因，但 `QuestionVersionPublic` 无字段可读、
  `QuestionDraftInput` 无字段可写（且该 schema 是 `additionalProperties: false`）；
  ③ `tags` 自 `CHG-0008` 起可写可读，但 `GET /questions` 只声明三个参数——教师能给 106 道题打标签，
  **却无法问"进程调度那几道是哪些"**，而检索正是标签的全部价值。
- **变更文件**：
  - `openapi/b3.yaml`：新增 `GET /api/v1/questions/{question_id}/diagnostics` +
    `ComparisonDiagnostics`；`QuestionVersionPublic` 新增 `revision_note`/`revision_diff` +
    `RevisionDiff`；`QuestionDraftInput` 新增 `revision_note`；`GET /questions` 新增 `tags` 查询参数
  - 六个契约文件同步 0.8.0
- **受影响模块**：B3 接线与落库；B1 出题/筛选界面（诊断结论必须与 `RQ-T-10` 的带
  `confidence: advisory` 的模型建议**区分开**）；MAIN 契约与锁
- **是否破坏兼容**：否（新增端点 + 三个可选字段 + 一个可选参数）
- **迁移方式**：一次性切换
- **验证**：门禁覆盖版本/摘要一致性；**三条实现侧验证未完成**（`revision_diff` 键集合断言与受保护
  词汇不出现、`tags` 全匹配语义、诊断空列表 ≠ 未检查）
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：删除端点/字段/参数并重锁；回滚须同时在 B3 追踪表里把三项能力标为不可用

**详细裁决**：[changes/CHG-0013-b3-quality-surfaces.md](../docs/contracts/changes/CHG-0013-b3-quality-surfaces.md)

---

## 0.9.0 — 隔离区复核台与证据包（CHG-0014）

- **级别**：P1 增补
- **状态**：已生效
- **动机**：两处**数据一直在写、却没有读出口**（与 CHG-0013 同类）。
  ① `b2.intake_quarantines` 自邮件接收路径建成起就在记录无法解析作业标识或被拒的来件，但**没有
  任何读取路径** —— 审计的措辞很准确：从教师角度看，未匹配的邮件**无声无息地不见了**。学生说
  "我交了"、教师查不到、系统里也没地方查得到，这不是少一个页面，是**交付链断了一环**。
  ② 成绩争议要用证据回答，而证据必须**可移动**：一个没登录本部署的复核者应当能仅凭文件判断判分
  是否成立，而现有报告端点要求在线且不含重现方式。
- **变更文件**：`openapi/b2.yaml` 新增 `GET /api/v1/intake/quarantines`、
  `POST /api/v1/intake/quarantines/{id}/resolve`、`GET /api/v1/evaluation-runs/{id}/appeal-pack`
  与 `IntakeQuarantineView`、`AppealPack`；六个契约文件同步 0.9.0
- **受影响模块**：
  - B2 实现三个端点（手动归属**重跑相同校验**；证据包**移除宿主绝对路径**且**不扩大可见范围**）
  - B1 教师侧隔离区复核界面 + 证据包下载
  - MAIN 契约与锁；`B2/module.yaml` 与 descriptor 补 `/api/v1/intake` 前缀（已在本次变更中同步）
- **是否破坏兼容**：否（三个端点均新增）
- **迁移方式**：一次性切换
- **验证**：门禁覆盖版本/摘要与路由前缀。**四条实现侧验证未完成**（手动归属仍被校验拒绝、
  证据包不含宿主路径、导出不扩大可见范围、未匹配邮件可被找到）
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：删除端点与 schema 并重锁；**同时**移除 `/api/v1/intake` 前缀，否则路由门禁会报
  "声明的前缀不覆盖任何契约路径"

**详细裁决**：[changes/CHG-0014-quarantine-and-appeal-pack.md](../docs/contracts/changes/CHG-0014-quarantine-and-appeal-pack.md)

---

## 0.10.0 — 题目质量热力图（CHG-0015）

- **级别**：P1 增补
- **状态**：已生效
- **动机**：`RQ-B-3-30` 的统计只能消费去标识化事件，因此 B3 拿到的是**分数分桶**，看不到逐用例与逐规则的细节 —— 而这两样正是判断「这道题有没有区分度」所需要的：某个用例是不是**所有人都过不了**；某条静态规则是否**从未命中过任何提交**；失败里有多少是 `infrastructure_error`（**系统的问题，不是题目的难度**）。这些数据属于 B2，因此聚合也归 B2；两者**输入不同**，能回答的问题也不同。
- **变更文件**：`openapi/b2.yaml` 新增 `GET /api/v1/evaluation-runs/quality-summary` 与
  `EvaluationQualitySummary`；六个契约文件同步 0.10.0
- **受影响模块**：B2 实现聚合（**先注册字面路由**，否则会被 `{evaluation_run_id}` 吞掉，表现为令人困惑的 404/422）；B1 教师侧质量视图；MAIN 契约与锁
- **是否破坏兼容**：否
- **迁移方式**：一次性切换
- **验证**：门禁覆盖版本/摘要。**四条实现侧验证未完成**（路由顺序、只输出计数、三态不被合并、`unmeasured_runs` 可见）
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：删除端点与 schema 并重锁，同时在 B2 追踪表与创新清单里标回未交付

**详细裁决**：[changes/CHG-0015-quality-heatmap.md](../docs/contracts/changes/CHG-0015-quality-heatmap.md)

---

## 0.11.0 — `updateQuestionDraft` 的响应声明与实现不符（CHG-0016）

- **级别**：P2 语义（改正错误的响应声明，**线缆行为不变**）
- **状态**：已生效
- **动机**：同一个 URL 声明了两种实体形状，而其中一种是错的。`PATCH /api/v1/questions/{question_id}` 的 200 声明为 `QuestionVersionPublic`，同路径的 `GET` 声明为 `QuestionPublic`，而实现自 Phase 01 起两条路径都返回 `QuestionPublic`。**判定依据不是"谁改起来省事"，而是声明是否可表达**：`QuestionDraftInput` 可写 `title`（必填）与 `tags`，而 `QuestionVersionPublic`（`additionalProperties: false`）**两者都没有** —— 一个无法表达"请求刚刚改动的字段"的响应 schema 就是错的。该错误**已经造成了真实缺陷**：B1 的出题写路径按生成的类型读取 `version.question_version_id` 与 `version.version`，二者在运行期恒为 `undefined` 并被写进审计日志，而 TypeScript 因契约声明错误而无法发现。
- **变更文件**：`openapi/b3.yaml` 中 `updateQuestionDraft` 的 200 引用
  `QuestionVersionPublic` → `QuestionPublic`；六个契约文件同步 0.11.0
- **受影响模块与需要做的改动**：**B3 无需改动**（实现本就是这个形状）；**B1 需要改** `useAuthoring.ts` 的 `useUpdateQuestionDraft`，改为消费 `QuestionPublic` 并从 `versions[0]` 取 `question_version_id`/`version`；MAIN 契约与五份锁
- **是否破坏兼容**：否。服务端线缆行为完全不变，本变更只是让声明追上实现。生成的客户端类型会变化，因此**这是把运行期静默 `undefined` 变成编译期可见错误**，是收紧而非破坏。
- **迁移方式**：一次性切换。**不**给响应加形状开关或 `oneOf`——两种形状并列会强迫每个消费者处理一个永不出现的分支，那是把契约错误转嫁给所有客户端。
- **同时判定为不成立**：B3 上报的"契约描述把 `severity` 第三值写成 `note`"经全量检索**不成立**（三处 severity 枚举全部是 `[error, warning, info]`，`note` 只出现在无关散文中），因此**不修改**严重度枚举或描述。详见 CHG-0016 §5。
- **验证**：门禁覆盖版本/摘要一致性。**两条实现侧验证未完成**（B3 断言端点真实返回键集合等于 `QuestionPublic`；B1 修好消费方后日志字段为真实值而非 `undefined`）
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：把引用改回 `QuestionVersionPublic` 并重锁；回滚会重新引入 B1 的静默 `undefined` 缺陷，因此必须同时在 B1 追踪表里记回该缺陷，而不是只回滚契约

**详细裁决**：[changes/CHG-0016-question-patch-response-shape.md](../docs/contracts/changes/CHG-0016-question-patch-response-shape.md)

---

## 0.12.0 — 草稿写入的省略语义：省略即保留（CHG-0017）

- **级别**：P2 语义（声明并收紧既有行为；线缆格式不变）
- **状态**：已生效
- **动机**：`QuestionDraftInput` 的 `cases` 与 `reference_answer` 都是可选字段，但契约**从未说明省略意味着"保持原样"还是"清空"**，而实现与契约相反：契约的 `required` 不含 `cases`，实现的 `cases: tuple[TestCaseInputModel, ...] = Field(min_length=1)` 无默认值因而**必填**。实测省略 `cases` → `ValidationError: Field required`（即 422）。**所以这不是"契约沉默"，是"契约写错了"**——与 CHG-0016 同类、方向相反：那次实现比契约宽松，这次实现比契约严格。B1 因此拒绝提交"只改标题"的编辑（不肯在两种相反语义之间赌），这是对的。
- **为什么不做更小的改动**：把 `cases` 标成必填只需一行，也能让契约与实现一致。放弃它是因为它把**受保护内容的一次往返固化成契约要求**：若 `cases` 必填，则每次编辑（含只改标题）都必须把**隐藏用例与参考答案**送到浏览器再送回来。本项目专门做了"执行者 ≠ 记录者"的拆分来避免这类暴露，让受保护内容为了改一个标题而出一次门与那条设计意图直接冲突。**这是两种正确性之间的取舍，不是拿方便换严谨。**
- **变更文件**：`openapi/b3.yaml` 的 `QuestionDraftInput` 描述、`reference_answer` 描述、`cases` 描述；六个契约文件同步 0.12.0
- **受影响模块与需要做的改动**：**B3** 把 `cases` 改为可选，并只在字段**被提供**时调用 `replace_cases`（用 `model_fields_set` 判定"是否提供"，与 `revision_note` 同一套做法）；`reference_answer` 现有行为已正确，保持不动。**B1** 在 B3 落地**之后**才可放开"只改标题"的保存——提前放开会被 422 拒绝，界面上看起来像保存失败。MAIN 契约、五份锁、五份 `module.yaml`、四个描述符
- **是否破坏兼容**：否。线缆格式、`minItems`、`required` 列表均未改变；变的是**语义被写明**，且实现向契约靠拢（放宽，而非收紧）
- **迁移方式**：一次性切换。**不提供**"清空全部用例"的操作：没有用例的版本无法被评测，那是一个其余系统都得当作"坏了"而非"空"的状态，与其为它设入口不如让它不可达
- **验证**：门禁覆盖版本/摘要一致性；新增的静态描述符检查确认四个 `plugin.py` 与五份清单同步。**五条实现侧验证未完成**（省略 `cases` 返回 200 且用例集合逐字节不变；省略时受保护内容未被读取；提供时整体替换；`cases: []` 在写入前被拒；只改标题不改变参考答案）
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：删除语义声明、把 `cases` 标回必填并重锁；回滚会让"只改标题"重新不可表达，并让受保护内容重新成为每次编辑的必经内容，因此必须同时在 B1 追踪表里记回该限制

**详细裁决**：[changes/CHG-0017-omission-preserves-draft-fields.md](../docs/contracts/changes/CHG-0017-omission-preserves-draft-fields.md)

---

## 0.13.0 — AI 评分参考：`EvaluationCommentary.advisory_score`（CHG-0018）

- **级别**：P2 语义增补（新增一个可空子对象与一个 schema；无既有形状改变）
- **状态**：已生效
- **动机**：负责人（2026-09-20）要求增加"AI 可以提供评分参考"。这与 `CHG-0011` 的一条**刻意设计**正面冲突——那次为 `EvaluationCommentary` 写了整段描述说明它**没有 `score` 字段**，理由是"有了它，消费者迟早会把评语当成评分输入"。
- **为什么是加字段而不是维持原样**：那条理由仍然成立，但它指向的结论不是"不要建模"，而是"**不要建模成一个看起来像分的形状**"。不建模它并不会让它消失——评语里写一句"按宽松策略大致能得 8 分"已经是一个分数主张，只是完全没有结构可以断言。让它消失是做不到的，让它可审计是做得到的。
- **变更文件**：`openapi/b2.yaml` 新增 `AdvisoryScore`；`EvaluationCommentary` 新增可空 `advisory_score` 并改写描述（**正面回应**原句，而不是删掉它）；`disclaimers` 的描述扩到覆盖分数参考；六个契约文件同步 0.13.0
- **关键设计**：① 它是**子对象**，消费者只能写 `commentary.advisory_score.score`——访问路径本身在代码里说明它不是权威分；② 命名用 `advisory` 而非 `reference`，因为 `reference_answer` / `reference_attestations` 已占用"reference"；③ **`max_score` 由 B2 从证据填入**（各用例权重之和，是可复算的事实），模型只给 `score`/`rationale`/`confidence`；④ 越界（负或超满分）判为**生成失败而非截断**——截断会把"模型说了什么"悄悄改成"我们允许它说什么"
- **受影响模块与需要做的改动**：**B2** prompt 改为要求 JSON 对象并解析出两个产物、`max_score` 由证据填入、落库新列、响应返回新字段，并补"参考分进不了分数轨"的断言；**B1** 与权威分**并列**展示且样式不得让参考分显得更权威、原样显示 `disclaimers`；MAIN 契约、五份锁、五份 `module.yaml`、四个描述符、`rq-catalog.md` 新增 `RQ-T-30`
- **安全与隐私检查**：输入白名单与 `RQ-T-20` **完全相同**（同一次生成、同一份结构化证据，永不读学生源码/参考答案/隐藏用例/期望输出）。因此**没有新增数据出境面**：模型看到的仍只是已落库的脱敏证据。
- **是否破坏兼容**：否。`advisory_score` 缺省为 `null`，既有消费者读到的对象形状不变
- **迁移方式**：一次性切换，不保留兼容层。**不提供**"只生成参考分、不生成评语"的开关——那会产生一个没人能说清含义的状态组合
- **验证**：门禁覆盖版本/摘要一致性。**实现侧验证未完成**（`CHG-0018` §7 的五条：参考分进不了报告/成绩/导出、删评语重放分数不变、默认关闭无出网、越界即失败、`max_score` 来自证据）
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：删除 `AdvisoryScore` 与 `advisory_score`，重新运行 `scripts/relock_contracts.py`，版本回到 0.12.0；同时把 `ADR-0014` 改为"拒绝"并撤销 `RQ-T-30`，而不是只删字段

**详细裁决**：[changes/CHG-0018-ai-advisory-score.md](../docs/contracts/changes/CHG-0018-ai-advisory-score.md)

---

## 0.14.0 — 题库标签覆盖度：让"哪些知识点有多少题"成为可读的事实（CHG-0020）

- **级别**：P1 增补（一个新端点 + 一个 schema）
- **状态**：已生效
- **动机**：`tags` 能写（`CHG-0008`）能查（`CHG-0013`），但它们的**分布没有出口**。`CursorPage` 只有 `next_cursor`、**没有总数**（`common.yaml:63`），而分页下"把题库数一遍"不是读者能做的动作。于是"这个知识点是两道题还是二十道"这个问题，只能靠人一页页翻。
- **变更文件**：`openapi/b3.yaml` 新增 `GET /api/v1/questions/coverage` 与 `QuestionTagCoverage`；六个契约文件同步 0.14.0
- **关键设计**：① **只返回计数**，刻意不含 `question_id` 列表——带上 id 它就从"分布"变成"逐题翻查题库的旁路"（与 `CHG-0015` 同一条理由）；② 可校验的恒等式是 **`tagged_questions + untagged_questions == total_questions`**，而**不是** `sum(tags[].question_count) + untagged == total` —— 一道题可带最多 20 个标签，逐标签计数**按设计重叠**。起草本变更时第一版写错了这个式子，已在契约描述里写明正确读法；③ 端点**声明在 `/questions/{question_id}` 之前**，否则会被路径参数吞掉（`quality-summary` 已经踩过一次）；④ `published_only` 默认 `true`，与 `listQuestions` 同一默认同一理由：忘了传参数必须少看见、不能多看见
- **受影响模块与需要做的改动**：**B3** 实现端点（合计用 `count(*) FILTER` **各自计数而非相减**，逐标签用 `jsonb_array_elements_text` 展开后一次 `GROUP BY`；**不建预聚合表**——那会引入一个需要维护的第二事实源，而当前数据量下没有必要）；**B1** 覆盖度视图（可选，未开工）；MAIN 契约、五份锁、五份 `module.yaml`、四个描述符。**更正（2026-09-20）**：本行原写"走既有 `ix_questions_tags` GIN 索引"，**该断言已被实施侧的 `EXPLAIN ANALYZE` 推翻**——jsonb 上的 GIN 只服务包含/存在类谓词（`@>`、`?`），而集合返回函数展开没有可用操作符类；实测计划为 `Index Scan using ix_questions_course_id → Function Scan → HashAggregate → Sort`（10 行，0.160 ms）。结论不变，详见 `CHG-0020` §5
- **明确否定并写明理由的三件相邻想法**：**知识点图谱**（B3 没有知识点模型，标签是自由字符串、只有形态校验、**无受控词表**——图谱需要一张人工维护的本体，那是课程内容工作）；**重复题目检测**（需要题目间相似度，B3 不存任何可比向量，也不该为此引入依赖，且"重复"的判定标准没有权威答案）；**难度自适应推荐**（B3 只消费去标识化事件、只有分数分桶，没有逐题难度参数，也没有学生个体历史）。记下这些是让后来者看到"被考虑过并否定"，而不是"没人想到"
- **安全与隐私检查**：响应只含计数与标签字符串（标签是教师自己写的公开元数据，已在公开 DTO 中）；不调用模型、不新增依赖、不引入新的数据出境面
- **是否破坏兼容**：否。新增一个端点与一个 schema
- **迁移方式**：一次性切换，不保留兼容层
- **验证**：门禁覆盖版本/摘要一致性。**实现侧验证未完成**（`CHG-0020` §8 的五条，含合计校验、跨课程 `403`、学生只见已发布、响应无任何 id、空标签库不报错）
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：删除端点与 schema，重新运行 `scripts/relock_contracts.py`，版本回到 0.13.0。纯读，无数据影响

**详细裁决**：[changes/CHG-0020-question-tag-coverage.md](../docs/contracts/changes/CHG-0020-question-tag-coverage.md)

---

## 0.15.0 — 参考解答验证的对外接口（含它缺失的输入通道）、三处契约修复与一处只能宣布的平局（CHG-0019 / CHG-0021 / CHG-0022 / CHG-0023 / CHG-0024）

- **级别**：P1 增补（两个新端点 + 两个新 schema）+ P2 语义（三处修复）
- **状态**：已生效（契约）；**实现侧排期**（`CHG-0019` 的 B2 端点、`CHG-0023` 的 B3 端点、B1 的入口）
- **动机**：四件事在同一批落地，因为它们都要动同一组文件。
  ① `CHG-0008` 的发布存证门禁是真的，而它"执行者 ≠ 记录者"的前提让**出题界面无法完成发布**——
  教师不能自我声明，浏览器不能持有 `serviceToken`。`ADR-0015` 裁决为 **B2 执行、B3 记录、教师一键触发**。
  ② `resolveIntakeQuarantine` 的契约正文"重跑与自动路径相同的校验"在数据模型下**不可判定**
  （隔离表不存报文与摘要，而响应集合里没有 `503`，反证契约不打算让它依赖邮箱），且契约对
  `detail` 的长度与 `resolved` 的省略语义写的是**与实现相反的事实**。
  ③ 同一个"标签"值集在契约里有**四种写法**，其中两个**输出**字段什么都没说。
  ④ **`CHG-0019` 起草时漏了一个必需输入**：端点要 B2"执行参考解答"，而契约里**没有任何通道**
  把参考解答交付给 B2。B2 实施时按规程停下上报，`CHG-0023` 记下并补上。
  另有 B3 上报、MAIN 用真实端口复测确认的第五件：**同一请求既未认证又不合法时，B2/B4 给 `401`、B3 给 `422`**。
  ⑤ **用契约校验真实响应时抓到第四处"契约写不出实现合法产出的值"**：`QuestionVersionSummary.published_at`
  与 `QuestionVersionPublic.published_at` 都声明为非空 `Timestamp`，而**草稿版本没有发布时间**——
  实测库里 7 个草稿全部为 `NULL`（103 个已发布全部非空），于是**任何带草稿的题目都无法被严格消费者读取**，
  而带草稿是出题流程的常态（`CHG-0024`）。
- **变更文件**：`openapi/b2.yaml`（新增 `POST /api/v1/reference-verifications` 与 `ReferenceVerification`；
  `listIntakeQuarantines` 的 `resolved` 描述；`resolveIntakeQuarantine` 的正文与 `422` 语义；
  `IntakeQuarantineView` 的 `reason_code` 词表与 `detail.maxLength` 500 → 1000）；
  `openapi/b3.yaml`（**新增 `GET /api/v1/question-versions/{id}/reference-answer` 与 `ReferenceAnswer`**；
  `QuestionTagCoverage.tags[].tag` 补 `pattern`；`QuestionPublic.tags[]` 补长度、`maxItems` 与 `pattern`；
  **`QuestionVersionSummary`/`QuestionVersionPublic` 的 `published_at` 放宽为可空**）；
  `openapi/common.yaml`（`ProblemDetails` 说明各状态码语义是硬约束、**多个同时适用时顺序不受保证**，
  并写明两条稳定事实）；六份契约文件（含 `asyncapi/events.yaml`）同步 0.15.0
- **关键设计**：① 新端点**不落库**、**不返回受保护内容**（只有计数、逐用例结局与失败类别），
  粒度与报告端点的 `view=teacher` 同级；② 逐用例用 `passed: boolean` + `failure_category`，**复用**报告
  schema 的 8 值枚举而**不新造** `outcome` 词表——`CHG-0019` 初稿写的 `outcome` 与 `adapter_kind: string`
  都会新造词表，实施时改为复用 `adapter_kind` 的既有 3 值枚举（`check_shared_vocabularies` 现守 4 对副本）；
  ③ `detail.maxLength` 判为**契约写错**（数据库 CHECK 与 `MAX_QUARANTINE_DETAIL` 都是 1000，
  服务器会合法产出自己 schema 判为不合法的值）；④ `resolved` 省略语义判为**散文写错**，判据是**表达力**
  ——`boolean` 无法表达"两者都要"，省略若等于 `false` 就永久删除了"列出全部"的能力；
  ⑤ `401`/`422` 的平局裁决为**不受保证**而非强行统一：收敛会让 B2 丢掉"错误体形状由一处保证"这一性质，
  而 B3 要改约 17 条路由换来零可观察收益；⑥ **参考解答走独立端点而不是塞进 evaluation package**：
  只有验证路径需要它，而取包发生在**每一次评测**；放进包里等于每次评测都多带一份参考解源码，
  且会改编译器输出 ⇒ 改变每个已发布版本的 `package_digest` ⇒ 使已绑定进历史结果的摘要全部失配
  （`phase-02 §2.5.2` 记录过那 103 条摘要为何曾全部陈旧）。两处代价都不该由"多一个字段"引起
- **受影响模块与需要做的改动**：**B3** 新增参考解答端点（`b3.reference_answers` 与 `has_reference_answer()`
  已在仓库层就位，**无迁移、无新表**；`serviceToken` 复用既有 scheme）并落地 `CHG-0017`（`cases` 改为可选、
  读 `model_fields_set`）；**B2** 实现 `CHG-0019` 端点（复用 `HttpPackageSource` 取包、`runner/` 执行与比对、
  在 `B3Endpoint` 上加两个同源调用：取参考解答与 `recordReferenceAttestation`；**不新增凭据**），
  在 `B2/module.yaml` 声明新路由前缀，并按 `CHG-0021` 更新 `docs/api/contract.md`、按 MAIN 补上的
  `WP-B2-D` 定义同步其追踪表；**B1** 出题页增加"验证并发布"入口与三态呈现
  （未通过 → 展示逐用例失败类别；`infrastructure_error` → 明说"验证需要 Linux 沙箱环境"，**不得伪装成功**），
  并按 `?resolved=false` 表达"只看未归属"；MAIN 契约、五份锁、五份 `module.yaml`、四个描述符
- **安全与隐私检查**：`CHG-0019` 的响应字段逐条列出，**无**期望输出、隐藏用例输入或参考解答源码；
  调用者须先通过课程写权限判定（判定在服务端，按钮可见性不构成边界）。`CHG-0023` 的响应**是**受保护内容，
  因此收窄到 `serviceToken`（教师与学生不可调用），且**不新增出境面**：B2 本就能取到隐藏用例的期望输出。
  两处对 B3 的调用都复用**已存在**的服务令牌通道，**没有新增数据出境面，也没有新增凭据存放位置**。
  契约只声明字段与类型，**不放任何真实参考解答正文**（MAIN 硬规则 7）。`CHG-0021` 的可归属收紧
  （内容类拒绝一律 `422`）是**缩小**攻击面：它明确关掉"用人工归属绕过自动信封校验"这条路
- **明确否定并写明理由的想法**：把参考解答并入 evaluation package（权限与摘要两处代价，见上）；
  先实现"除取参考解答以外"的全部（端点将永远无法返回 200，验证项 2/3/4 无法验收，属部分实现）；
  把 `401`/`422` 强行定序；为覆盖度建预聚合表；给标签引入受控词表
- **是否破坏兼容**：否。均为新增或补约束；`CHG-0019` 收紧可归属集合，但该端点此前**没有实现**，
  不存在依赖旧语义的消费者。**`0.15.0` 被修订而不是另开 `0.16.0`**：该版本尚未被任何模块实现消费，
  且这不是两次变更，是**一次变更没写完**——补上它比留一个"已生效但不可实现"的端点在语义上诚实
- **迁移方式**：一次性切换，不保留兼容层
- **验证**：门禁覆盖版本/摘要一致性（`check_shared_vocabularies` 现登记 **4 对**词表：`language`、
  `failure_category`、`adapter_kind`×2）。**实现侧验证未完成**，逐条见各 CHG 的验证节
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：删除两个端点与两个 schema、还原四处文本、重跑 `scripts/relock_contracts.py`，版本回到 0.14.0。
  **回滚后必须把 `CHG-0021` §1、`CHG-0022` §1 与 `CHG-0023` §1 的缺口重新登记回 `phase-02`**，
  而不是让契约恢复成"看起来完备、实现只能猜"的状态

**详细裁决**：[CHG-0019](../docs/contracts/changes/CHG-0019-reference-verification-endpoint.md) ·
[CHG-0021](../docs/contracts/changes/CHG-0021-quarantine-contract-repairs.md) ·
[CHG-0022](../docs/contracts/changes/CHG-0022-tag-shape-declarations.md) ·
[CHG-0023](../docs/contracts/changes/CHG-0023-reference-answer-channel.md) ·
[CHG-0024](../docs/contracts/changes/CHG-0024-draft-published-at-nullability.md)

---

## 0.16.0 — 让发布闭环可执行：三处声明补全（CHG-0026 / CHG-0027 / CHG-0028）

- **级别**：P2 语义（全部是"把已成立或必须成立的事实写成声明"；不改任何字段、类型或状态码集合）
- **状态**：已生效（契约）；**`CHG-0028` 需要 B3 改实现**，另两条无实现改动
- **动机**：三件事同批，**因为它们是同一类**——契约没有把决定实现行为的前置条件写下来。
  ① `getEvaluationPackage` 对**草稿**返回 `409`、而 `recordReferenceAttestation` **只接受草稿**
  ⇒ "验证草稿 → 存证 → 发布"**在真实环境里依然不可能**，教师依旧卡在发布——**而那正是 `CHG-0019` 存在的唯一理由**。
  ② `reference-answer` 的 `409` 说明**同段里给了两种读法**（"没有参考解答" vs "状态使验证不可能"），
  实施侧必须猜哪一句是判据。③ `reason_code` 的 19 项闭合词表只写在 **description 表格**里，
  于是消费者只能手抄字段表——违反"字段定义只在 `contracts/**`"。
- **变更文件**：`openapi/b3.yaml`（`getEvaluationPackage` 的 summary/description/`409` 语义——**草稿也服务**、
  收窄 "immutable"、并**更正一句假话**："The response carries reference answers" 与事实不符，
  参考解答有自己的通道 `CHG-0023`；`recordReferenceAttestation` 写明**只接受草稿**及 `409` 含义；
  `getReferenceAnswer` 的 `409` **点名两种情形**并要求 `detail` 可区分）；
  `openapi/b2.yaml`（`IntakeQuarantineView.reason_code` 增加 19 项 `enum`）；
  `schemas/evaluation-package.schema.json`（`created_at` 说明草稿与已发布的区别）；六份契约文件同步 0.16.0
- **关键设计**：① **草稿也服务评测包**，`created_at` 用**内容自身的时间戳**（草稿没有 `published_at`）、
  **跳过**摘要比对（草稿没有已记录的摘要），但响应**仍然给出** `package_digest`——它是"本次编译出的内容的摘要"，
  诚实且只是尚未被任何记录绑定；② **明确否决**"让存证也能写在已发布版本上"：那会把门禁放到冻结**之后**，
  等于取消 `CHG-0008` 的门禁；③ `reason_code` 只给**响应字段**加 `enum`，**查询参数刻意不加**——
  那会把"用不存在的码筛选"从返回空页变成 `422`，是**行为变更**而非补声明，需要单独裁决；
  ④ 可归属的那一对值**留在散文里**：做成 `x-` 扩展会得到一份**没有任何工具核对的"机器可读"副本**，
  而**假的机器可读比散文更危险**（散文会让人去读实现，假机器可读会让人信任它）
- **受影响模块与需要做的改动**：**B3** 让 `load_evaluation_package` 接受草稿（`load_published_snapshot`
  需要一条不要求 `published_at` 的兄弟路径），**无迁移**；**B2** 无代码改动（其草稿 `409 → 422` 映射保留，
  它仍覆盖"没有可编译内容"的情形）；**B1** 无改动；MAIN 契约、五份锁、五份 `module.yaml`、四个描述符
- **安全与隐私检查**：草稿的包含隐藏用例与期望输出，与已发布版本**同级**，调用方不变（`serviceToken`，
  当前只有 B2）⇒ **不新增出境面**。唯一新增的暴露是"未冻结内容的受保护部分会经该通道外发"，
  而那是**必需的**：验证的定义就是"在一道题发给学生**之前**，用它的真实用例检查它的参考解答"。
  草稿的包**不进入任何记录**（不写摘要、不落库），因此不会变成第二份事实源
- **明确否定并写明理由的想法**：把存证改为可写在已发布版本上（见上）；给查询参数 `reason_code` 加 `enum`；
  用 `x-` 扩展承载"可归属"这一对值
- **是否破坏兼容**：否。`CHG-0028` 只是**放宽**（草稿从 `409` 变 `200`），`CHG-0027` 只收紧到实现**已经保证**的集合，
  `CHG-0026` 只改描述。**但必须写明**：`CHG-0019` 的验证项 7.2/7.3/7.4 在此之前**无法执行**
- **迁移方式**：一次性切换，不保留兼容层
- **验证**：门禁覆盖版本/摘要一致性。**实现侧验证未完成**：`CHG-0028` §9 的 6 条、`CHG-0026` §8 的 4 条、
  `CHG-0027` §9 的 4 条
- **摘要**：由检查工具计算后写入五份 `contracts.lock`（B1–B5）
- **回滚方式**：还原上述文本、重跑 `scripts/relock_contracts.py`，版本回到 0.15.0。
  **回滚后必须把 `CHG-0028` §1 的矛盾重新登记回 `phase-02`，并把 `CHG-0019` 的状态改回"目的未达成"**
  ——不要让它退回成一个"看起来能做、实际卡在同一处"的功能

**详细裁决**：[CHG-0026](../docs/contracts/changes/CHG-0026-reference-answer-conflict-semantics.md) ·
[CHG-0027](../docs/contracts/changes/CHG-0027-reason-code-enum.md) ·
[CHG-0028](../docs/contracts/changes/CHG-0028-draft-package-preconditions.md)

> **`CHG-0025`（草稿内容的读出口）不在本批**：它是**新增一个能力**，而本批三条都是"把已成立的事实写成声明"。
> **一批变更只做一类事**——这条规则就是为了避免 `§3.16` 那种"变更文件清单照计划写"的错误重演。

---

## 0.17.0 — 自助注册、邮箱验证码与注册白名单（CHG-0029）

- **级别**：P1 增补（三条新路径）；其中 409/422/429 的语义沿用 common.yaml 既有定义，不新增错误语义
- **状态**：已生效
- **动机**：用户要求账号“注册即可登录（无审核激活）”，注册界面强制收集 用户名 / 密码 / 姓名 / 学号 / 邮箱 / 验证码，
  并使用管理员导入的 姓名+学号 名单校验身份；**登录只保留用户名 + 密码**（现有 createSession 一字未改）。
  这三条路径是 B4 此前完全不存在的能力：没有注册端点、没有发信组件、没有平台级注册白名单。
- **变更文件**：
  - openapi/b4.yaml：新增 POST /api/v1/auth/registrations/code（
equestRegistrationCode）、
    POST /api/v1/auth/registrations（createRegistration）、
    POST /api/v1/registration-allowlists（
eplaceRegistrationAllowlist，管理员）、
    GET /api/v1/registration-allowlists（getRegistrationAllowlist，管理员）
  - 六份契约文件同步 info.version（含 syncapi/events.yaml）
- **受影响模块与需要做的改动**：
  - **B4**：新增迁移 20261020_0003（
egistration_allowlist、
egistration_allowlist_batches、
    
egistration_codes 三张表、users.created_via 列、users 的 lower(btrim(email)) 部分唯一索引）、
    发信模块与 SMTP 配置、三条端点与路由声明
  - **B1**：新增 /register 页、未登录强制跳转 /login（含回跳）、登录页返回原页
  - **B2 / B3 / B5**：**无改动**。登录请求体、令牌声明与 JWKS 形状均未变化，本地验签不受影响
- **是否破坏兼容**：否。全部为新增路径与新增表；createSession 的请求体仍是 {username, password}。
  唯一需要写明的“收紧”是：users.email 在数据库层获得**非 NULL 时唯一**的约束（大小写与首尾空格归一后），
  这会让“同一邮箱注册两个管理员账号”从可行变成 409
- **迁移方式**：一次性切换，不保留兼容层。若存量 users 中存在归一化后重复的邮箱，迁移会**明确失败**
  并要求先治理数据，而不是静默挑选一条
- **验证**：**未执行**。本机没有 uv/模块虚拟环境/PostgreSQL，也没有 B1 的 
ode_modules，
  因此 checks.py、
elock_contracts.py、
uff、pytest、pnpm * 都无法运行。
  摘要由 SDK 的 contract_digest()（MAIN/sdk/src/autograder_platform/contracts.py）直接计算后写入五份锁；
  该文件是 checks.py 委托的同一实现，但**仍应在有环境的机器上重跑** python MAIN/scripts/relock_contracts.py --check
  与 uv run pytest、pnpm verify
- **摘要**：见五份 contracts.lock（由 contract_digest() 计算，此处不复制）
- **回滚方式**：还原本批文本与版本号、回退迁移 20261020_0003、移除 B4 的注册路由与 B1 的注册页，
  然后重跑 scripts/relock_contracts.py；版本回到 0.16.0

### 0.17.0 修订 — 让 P14 管理员工作区可据契约实现（无 CHG 编号）

- **级别**：P2 语义（补全 `UserSummary`、`createUser` 响应体与 `deleteUser` 的一个错误码；
  不新增路径、不改请求体、不删除既有字段）
- **状态**：已生效
- **动机**：P14（`/admin/users`）的两个标签要求"展示账号状态并在停用后如实反映""多管理员并发
  改角色不静默覆盖""停用自己不被当成普通成功"。三条在 0.17.0 契约里都没有依据：
  ① `UserSummary` 没有 `is_active`，而 `deleteUser` 是**软停用**，于是"账号是否已停用"在契约里
  无处可读——页面只能把"点过按钮"当成停用成功，这与 `RQ-B-4-50` 要求的账号状态可见直接冲突；
  ② `UserSummary` 没有 `updated_at`，而 `updateUser` 的唯一并发保护是 `expected_updated_at`：
  客户端拿不到当前值，就只能省略它（并发编辑互相覆盖）或猜一个（永远 409）；
  ③ `deleteUser` 的 `204` 对"停用自己"是**不可报告**的——该请求本身会撤销发起者的会话。
- **变更文件**：`openapi/b4.yaml`
  - `UserSummary`：新增 `is_active`（必需）、`updated_at`（必需），并写明两者各自由谁产生、
    `updated_at` 与 `updateUser.expected_updated_at` 的对应关系；
  - `createUser`：`201` 增加响应体 `{user_id}`（B4 早已返回该值，契约此前无 schema）；
  - `deleteUser`：增加 `409`，语义为**拒绝停用调用者自己的账号**（防自锁），并把
    "停用 ≠ 物理删除""重新激活不在本契约"写进 operation description；
  - `listUsers`：`role` 查询参数的说明明确它匹配**平台**角色（课程作用域授权不算），
    并写明契约没有姓名/用户名搜索。
- **受影响模块与需要做的改动**：**B4** 在 `_user_document` 中返回 `is_active`/`updated_at`、
  角色筛选只匹配平台角色、`delete_user` 拒绝自停用并返回 `409`（有测试）；
  **B1** 生成类型重新生成后 `UserSummary` 多两个字段，P14 页面据此展示状态、发送
  `expected_updated_at`；`B2/B3/B5` 无改动（不消费 `UserSummary`）。
- **是否破坏兼容**：否（纯增量）。**但需写明**：`UserSummary` 的两个新字段是 `required`，
  任何自行构造该对象的生产者都必须补上它们；`deleteUser` 新增的 `409` 只出现在
  "管理员停用自己"这一条路径上，其他既有调用不受影响。
- **迁移方式**：一次性切换，不保留兼容层（无数据库结构变化，无迁移文件）。
- **验证**：见本批次提交说明；`pnpm api:check`、`pnpm typecheck`、相关 Vitest 与
  `python MAIN/scripts/relock_contracts.py --check` 的结果以**实际执行**为准，
  B4 的 ruff/pytest 需要 uv 环境与 PostgreSQL 容器，本机未具备。
- **摘要**：见五份 `contracts.lock`（由 `contract_digest()` 计算，此处不复制）
- **回滚方式**：还原上述四段文本，重跑 `scripts/relock_contracts.py`；模块版本仍为 0.17.0。

---

## 0.22.0 - 人工评分（老师亲自打分）与邮件正文可见

- **级别**：P1（新增 operation 与字段）
- **状态**：已生效
- **动机**：部分作业无法由执行判定（Unix 作业以邮件提交命令行，who/uname/ls -i 的输出依赖机器）。
  这类作业只能由教师判定，而此前分数只来自确定性评测，系统里没有"老师给分"的位置，也没有
  "待评分"状态——"交了但没评"于是被显示成"未交"。
- **新增 operation**：setManualGrade、
eleaseManualGrade、downloadSubmissionFile、
  getSubmissionIntakeMessage。
- **字段**：GradeRow.grade_status（deterministic|awaiting_manual|graded）、GradeRow.score_source。
- **原则**：人工分与机器分分表存储，带作者/时间/理由/历史；导出必须能回答"这个分谁给的"；
  waiting_manual 不计入未交；正文只留前 4000 字并脱敏。
- **影响模块**：B2（存储与写路径）、B1（待评分列表与打分表单）

## 0.21.0 — 合并两条 0.20.0 分支：P13 复核范围 + 名单导入 CSV

- **级别**：P1（**版本号冲突后的合并**，无新增字段）
- **状态**：已生效
- **动机**：两条分支各自以 `0.20.0` 发布了不同内容——P13 复核工作区的行级课程范围，与本次
  名单导入改为 CSV/XLSX——合并后的工作树是两者并集，摘要与任何一侧都不同。同一个版本号对应
  两份不同契约会让"锁摘要"失去意义，因此统一升为 `0.21.0`，内容为两侧并集。
- **内容**：`b2.yaml` 的复核隔离行级范围（成员五）+ `roster-import.schema.json` 与 `b4.yaml`
  的 CSV/XLSX 媒体类型（成员二）；其余文件仅版本号变化。
- **影响模块**：B1–B5 的锁与描述符，B1 生成类型

## 0.20.0 — 名单导入改为 CSV + XLSX（去掉 PDF）

- **级别**：P1 变更（媒体类型枚举收紧并替换）；无字段增删
- **状态**：已生效
- **动机**：名单来源是教务导出的 CSV/XLSX 表格，而 PDF 名单只能靠"两空格切列"猜测，猜错会把整列
  映射错，属于不可接受的风险。按产品要求：**接受 `text/csv` 与 XLSX，去掉 `application/pdf`**。
  CSV 没有容器签名，因此按 `.csv` 后缀识别、在解析时校验可解码（UTF-8/BOM → GB18030 回退）；
  XLSX 仍按 zip 签名识别。
- **影响模块**：B4（解析器与上传入口）、B1（上传控件接受 `.csv,.xlsx`）

## 0.19.0 — 作业单条读取、课序响应与创建响应成形（P04/P05/P12）

- **级别**：P1 增补（两处新增操作响应、一条新路径）；无字段删除，无兼容别名
- **状态**：已生效
- **动机**：作业详情页原先"取全部作业列表再按 id 本地查找"，一旦列表分页就得出错误结论；
  课序列表与课程/课序创建响应在契约里没有 schema，客户端只能靠候选键猜字段。三处缺口都由
  真实调用场景暴露，因此在本批次一并成形：
  1. `POST /api/v1/assignments` 补 `201` 响应体 `AssignmentPublic`（B3 早已返回该结构，契约只是没写）。
  2. 新增 `GET /api/v1/assignments/{assignment_id}`：`200 AssignmentPublic` / `401` / `403`（越权，
     不伪装成 `404`）/ `404`（不存在）。详情页据此单条读取。
  3. `b4.yaml` 以 `CoursePublic` 取代同义的 `CourseSummary`，并为
     `GET /courses/{course_id}/sections`、`POST /courses/{course_id}/sections`、`POST /courses`
     补 `SectionPublic` / `CoursePublic` 响应体。客户端不再读不透明行。
- **影响模块**：B3（新增 GET、201 响应）、B4（创建响应补全字段）、B1（生成类型与调用点）

## 0.18.0 — 结构化题目草稿、教师令牌夹具上传、学习提示上下文

- **级别**：P1 增补（新增操作与 schema；一处**收紧**并改正授权声明）
- **状态**：已生效
- **动机**：`RQ-T-10` 的扩展把"出题期辅助"从"给建议"扩到"按教学目标生成**结构化可编辑草稿**"，
  而这条能力此前在契约里没有承载入口；同时两个真实阻塞被记录：
  1. `POST /question-versions/{id}/fixtures` 被声明为 `internal` + `serviceToken`，而浏览器不可能
     持有服务令牌，于是 **file 题型在结构上无法从浏览器创建**（教师能选题型，却永远补不上夹具）；
  2. `AI-FLOW-01B` 需要 B2 在生成学生学习提示时读取**公开题目上下文**，而当时的契约里没有任何
     "只给 title/stem/language/tags/adapter" 的窄读，任何实现都只能复用会带出受保护内容的版本 DTO。
- **变更文件**：
  - `openapi/b3.yaml`：新增 `POST/GET/DELETE /api/v1/question-draft-generations*`、
    `GET /api/v1/question-draft-generations/capabilities`、
    `GET /api/v1/question-versions/{id}/learning-context`；`createQuestion` 增加可选查询参数
    `generation_id`；fixture 上传改为 `bearerAuth` + 课程写作用域。
  - `openapi/b3.yaml` 新 schema：`QuestionDraftGenerationRequest`、`QuestionDraftGeneration`、
    `QuestionDraftProposal`、`QuestionDraftProposalCase`、`QuestionDraftProposalFixture`、
    `QuestionDraftProposalAdapter`、`DraftGenerationWarning`、
    `QuestionDraftGenerationCapabilities`、`QuestionLearningContext`。
  - `openapi/common.yaml`：新增公共 `BadGateway`（`502`）响应——"上游答了但不可用"与
    "没有上游"（`503`）需要分开，否则配置缺失与模型乱答无法区分。
  - 其余契约文件的 `info.version` 同步到 `0.18.0`（`sync_contract_version.py`），五份
    `contracts.lock` 由 `relock_contracts.py` 重算。
- **受影响模块与需要做的改动**：
  - **B3**（生产者）：新增 `draft_generation`（模型边界与归一化）、`domain/draft_generations`
    （授权、预算、持久化、接受/丢弃）、`domain/catalog.load_learning_context`；迁移
    `20260915_0005`（`question_draft_generations` 受保护 + `ai_generation_usage` 去标识化账本）；
    fixture 上传先鉴权后处理负载；file 题型的"至少一个输入夹具"从 manifest 校验移到编译期。
  - **B1**（消费者）：重新生成 `src/api/generated/b3.ts`；P08/P09 增加生成面板、图片上传与夹具
    上传；P06/P07 按角色收口；`contracts.lock` 随版本更新。
  - **B2**（消费者）：学习提示改为调用 `learning-context` 取公开题目上下文（独立 schema，
    不含参考解/用例/期望输出）。
- **是否破坏兼容**：fixture 上传的**认证方式**变了（服务令牌 → 教师 bearer）。仓库内没有其他调用方
  （唯一消费者是 B1 出题页，本轮同步改）；**没有**保留双认证、代理或浏览器服务令牌。
- **迁移方式**：B3 `alembic upgrade head`；B1 重新生成类型。无数据迁移、不改已发布版本的冻结规则。
- **示例变更**：`POST /api/v1/questions?course_id=…&generation_id=…` —— 请求体仍是教师确认后的
  `QuestionDraftInput`，`generation_id` 只声明来源；B3 在同一事务里回填
  `accepted_question_version_id` 并清空候选正文。
- **验证**：`MAIN/host` 的契约/治理检查（`check_contract_parses_strictly`、
  `check_route_declarations`、`check_shared_vocabularies`、`check_contract_examples`、
  `check_requirement_baseline`、`check_document_encoding_and_links`）全部通过；
  `relock_contracts.py` 重算五份锁；B1 `api:check` 报告生成物与契约一致；B1 `tsc`/`eslint`/`vitest`
  全绿；B3 `ruff` 全绿，pytest 需 PostgreSQL（本地无实例，按任务书列为未验证）。
- **摘要**：见五份 `contracts.lock`（由 `relock_contracts.py` 计算，此处不复制）
- **回滚方式**：还原本批契约文本与版本号，回退 B3 迁移 `20260915_0005`，移除 B1 生成面板与
  B3 的四个新操作，然后重跑 `relock_contracts.py`；版本回到 `0.17.0`。

---

## 0.20.0 — 隔离区行级课程范围（P13 越权修复）与复核工作区（无 CHG 编号）

- **级别**：P1 增补 + P2 语义（新增两个响应字段与两个查询参数；把"按令牌不按行"改成行级授权）
- **状态**：已生效
- **动机**：P13 的强制验收门槛是"跨课程隔离真正成立"。现行契约在
  `listIntakeQuarantines` 的 description 里明确写着 **"Scoping is per token, not per row"**，
  而实现与测试也确实允许另一门课的教师读到本部署的全部隔离记录（`CHG-0021` 曾把它登记为
  缺口）。只要记录没有可验证的课程关联，"拥有任意课程权限"就等于"能读全局邮件隔离数据"。
  P13 需要把课程/课序变成可持久化、可查询的事实，并让 `resolve` 在写入前对**锁住的那一行**
  重新授权。题目质量侧同时需要一个可分享的、不要求教师手填 UUID 的版本入口（由 P07 带入
  `question_version_id`），因此本批也把该页面的筛选语义写进契约描述层。
- **变更文件**：`openapi/b2.yaml`
  - `IntakeQuarantineView`：新增**必需**的 `scope_course_id` / `scope_section_id`
    （`anyOf: [Uuid, null]`，成对为空或非空）。description 写明唯一来源是**匹配规则候选共识**，
    `not_matched`、跨课程/课序的 `ambiguous`、信封/附件拒绝一律 `null`，且不得从 mailbox、
    发件人、附件名或请求参数推测。
  - `listIntakeQuarantines`：新增可选 `course_id` / `section_id`（后者必须伴随前者）；
    删除"Scoping is per token, not per row"整段，改成行级语义（staff 只看被令牌作用域覆盖的行、
    未关联行只对管理员可见、query 只缩小范围且越界 403、SQL 谓词先于排序/limit/游标）；
    补 `422` 响应（实现对非法 `limit`/游标/`resolved`/`reason_code`/UUID 早已返回它）。
  - `resolveIntakeQuarantine`：description 增补"在行锁内按记录 scope 重新授权"；staff 对
    未关联/跨课记录 403；管理员可处置未关联行，其显式课程/课序选择只用于加载候选、不写回
    scope；并如实写明 B2 没有到 B4 名单的通道，因此不重跑名单成员关系校验。
  - 六份契约文件 `info.version` 同步到 `0.20.0`（`0.19.0` 已由 P04/P05/P12 的批次占用）。
- **受影响模块与需要做的改动**：
  - **B2**：迁移 `20260915_0015`（`intake_quarantines` 两列 + 成对 CHECK + 索引）；
    `intake/matching.py` 产出候选共识 `ScopeContext`；`intake/imap.py` 在同一事务持久化 scope；
    `intake/quarantine.py` 行级谓词与 `resolve` 行锁重查；`auth/authorization.py` 新增
    `require_quarantine_row_authority`；`EXPECTED_SCHEMA_REVISION`/`module.yaml` 推进到 0015；
    相关 pytest 改写（跨 scope 矩阵、管理员未关联行、查询越界 403）。
  - **B1**：重新生成类型；`/intake/quarantines` 与 `/quality` 合并为 `/review?tab=mail|quality`，
    删除旧页面/旧路由/旧导航入口；隔离列表增加课程/课序筛选、详情与安全归属（候选来自 B4 名单）；
    质量标签由 P07 带入 `question_version_id`，不再手填 UUID。
  - **B3/B4/B5**：无代码改动，仅同步版本声明（本批不新增跨模块端点）。
- **是否破坏兼容**：否（纯增量字段与参数）。需要写明两处**收紧**：① staff 不再能读未关联或
  跨课程的行（这是本批的目的，旧行为是已登记的缺口）；② `IntakeQuarantineView` 的两个新字段是
  `required`，任何自造该响应的生产者都必须补上（仓库内只有 B2 生产它）。
- **迁移方式**：一次性切换，不保留兼容层。历史隔离行没有、也无法证明课程归属，迁移**只加列**、
  把它们留成 NULL（保守：部署后仅管理员可见），不回填、不改写、不删除任何生产数据。
- **示例变更**：
  `GET /api/v1/intake/quarantines?resolved=false&course_id=…&section_id=…` →
  `{"items":[{"intake_quarantine_id":"…","reason_code":"ambiguous_match","scope_course_id":"…","scope_section_id":"…","resolved":false,…}],"next_cursor":null}`；
  未关联行 `{"scope_course_id":null,"scope_section_id":null}` 只出现在管理员响应里。
- **验证**：见本批提交说明与 `B2/docs/phases/active/phase-10-quarantine-row-scope.md`、
  `B1/docs/phases/active/phase-06-review-workspace.md` 的实际执行清单；本机无 Node/uv/PostgreSQL，
  因此 B2 pytest、B1 `tsc/eslint/vitest`、`pnpm api:check` 与真实迁移的 upgrade/downgrade 未执行，
  已逐条列出命令与风险。
- **摘要**：见五份 `contracts.lock`（由 `contract_digest()` 计算，此处不复制）
- **回滚方式**：还原本批契约文本与版本号、回退 B2 迁移 `20260915_0015`（会丢失 scope 关联）、
  移除 B1 的 `/review` 页面并恢复旧路由，然后重跑 `relock_contracts.py`；版本回到 `0.19.0`。

---

## 0.22.0 — 邮箱验证码找回密码（无 CHG 编号）

- **级别**：P1 增补（两个新的公开认证操作与一张 B4 表）
- **状态**：已生效
- **动机**：登录页此前**没有**找回密码入口，因为后端没有真实重置流程；用户一旦忘记密码，
  只能由管理员重建账号。本次补上完整闭环：注册邮箱 → 邮件验证码 → 设置新密码。两条新操作
  都不返回任何账号是否存在的信息，避免把"找回密码"变成账号枚举接口。
- **变更文件**：
  - `openapi/b4.yaml`：新增
    `POST /api/v1/auth/password-reset/code`（`requestPasswordResetCode`）与
    `POST /api/v1/auth/password-reset`（`completePasswordReset`）；
  - 六份契约文件 `info.version` 同步到 `0.22.0`（`0.21.0` 已被上游 P13/CSV 并集批次占用）。
- **语义**：
  - 发码 `202` 对任意合法邮箱都返回同一结构；只有属于**启用中账号**的邮箱才会真正收到邮件。
    TTL、重发窗口、小时上限复用注册邮件通道的既有配置；SMTP 未配置或投递失败为 `503`，
    且不留下可用验证码行。
  - 完成重置 `204`：消费验证码、替换 Argon2id 口令、撤销该账号全部 refresh 会话，
    并清理该账号的失败登录计数；已签发的 access token 只在剩余短 TTL 内仍有效。
  - 所有验证码失败（邮箱不存在、无可用码、错误、尝试次数耗尽）统一返回同一个 `422` detail。
  - 只保存绑定 `code_id` 的 SHA-256 摘要；明文验证码与口令不写数据库、日志或审计。
- **受影响模块与需要做的改动**：
  - **B4**：新增 `b4.password_reset_codes`（迁移 `20261027_0005`）、
    `POST /api/v1/auth/password-reset/code` / `POST /api/v1/auth/password-reset`、
    新邮件模板 `send_password_reset_code`、审计动作 `auth.password_reset.*`；
    `module.yaml` 迁移头推进到 `20261027_0005`。
  - **B1**：登录页增加「忘记密码？」入口与 `/forgot-password` 页面；注册 API 类型重新生成；
    登录密码框增加可持久显示的「显示/隐藏密码」按钮（修复失败后浏览器原生小眼睛消失）。
  - **B2/B3/B5**：无代码改动，仅同步契约版本声明与锁。
- **是否破坏兼容**：否（纯新增路径与表；既有认证、注册、会话契约不变）。
- **迁移方式**：新增表，一次性 `alembic upgrade head`；不修改既有行，不保留兼容层。
- **验证**：见本批提交说明与 `B1/docs/phases/active/phase-08-password-reset.md`；
  B4 的接口与迁移说明见 `B4/docs/phases/active/phase-04-password-reset.md`；
  本机无 PostgreSQL/NATS，B4 pytest 与真实迁移 upgrade/downgrade 未执行，已逐条列明；
  B1 的 `tsc` / ESLint / Vitest（46 文件 / 398 用例）/ `api:check` / `vite build` 与
  MAIN 契约/清单/文档门禁实际通过；Vercel 与 `Deploy AutoGrader backend` 对提交 `de4a0ee`
  均成功，线上公开发码接口对未知邮箱返回 `202`，B4 health 为 healthy。
- **摘要**：见五份 `contracts.lock`（由 `contract_digest()` 计算，此处不复制）
- **回滚方式**：还原本批契约文本与版本号、回退 B4 迁移 `20261027_0005`、移除 B1 的
  `/forgot-password` 页面与登录入口，然后重跑 `scripts/relock_contracts.py`；版本回到 `0.21.0`。
## 0.23.0 — 隔离区人工处置留痕与邮件摘要

- **级别**：P1 增补（新增 4 个响应字段与 1 个 operation；不改既有字段语义）
- **状态**：已生效
- **动机**：老师复核隔离邮件时只有邮箱/UID，认不出是哪封邮件；"驳回"没有出口，结构/附件类拒绝
  的记录永远留在待处理列表；处置后也没有"谁在何时处理"的留痕。此前的 `IntakeQuarantineView`
  只有 `resolved` 布尔、`resolved_student_id` 与 `resolution_note`，表达不了"已驳回"，也表达不了
  操作人与时间。
- **变更文件**：
  - `openapi/b2.yaml`：`IntakeQuarantineView` 增加 `subject`/`resolution`/`resolved_at`/`resolved_by`
    （均为 required，null 表示未记录）；新增 `POST /api/v1/intake/quarantines/{id}/dismiss`
    （`dismissIntakeQuarantine`）；`resolveIntakeQuarantine` 补充处置结果与留痕语义；列表
    `resolved` 描述改为"已处理（归属或驳回）/未处理"。
  - 六份契约 `info.version`、五份 `contracts.lock` 与模块清单同步到 `0.23.0`（`0.22.0` 已被找回密码批次占用）。
- **受影响模块与需要做的改动**：
  - **B2**：迁移 `20260916_0016`（四列 + 三个 CHECK，历史行保持空）；邮件入口记录主题头
    （可打印、折叠空白、≤200 字）；`resolve` 写 `attribution` 留痕；新增 `dismiss` 服务与路由
    （任何原因码都可驳回，行锁 + 行级授权 + 409 原子性保持不变）。
  - **B1**：生成类型重新生成；复核列表显示邮件摘要/失败原因/课程课序/状态/处理人+时间，
    操作列提供「归属学生」「驳回」；归属弹窗仍只提交 `student_id/note`，驳回提交 `note`。
  - **B3/B4/B5**：无行为改动，仅锁摘要与版本号随契约升级。
- **是否破坏兼容**：否（新增字段为 nullable、新增 operation；旧客户端忽略新字段仍可工作）。
- **迁移方式**：一次性加列/加约束；历史已处理行的处置结果与留痕为 `null`，界面显示"未记录"，
  不做回填与猜测。
- **示例变更**：
  `POST /api/v1/intake/quarantines/{id}/dismiss` `{"note":"附件是误报"}` →
  `{"intake_quarantine_id":"…","subject":"作业一提交","resolution":"dismissed","resolved":true,"resolved_at":"2026-10-27T08:00:00.000Z","resolved_by":"…","resolved_student_id":null,…}`。
- **验证**：B2 迁移/接口/邮件主题的 pytest 与 B1 `tsc/eslint/api:check/vitest/build` 见本次提交
  说明；真实 PostgreSQL 迁移 upgrade/downgrade 与 B2 API 行为在本机临时实例上执行。
- **摘要**：见五份 `contracts.lock`（由官方 `relock_contracts.py` 计算，此处不复制）。
- **回滚方式**：还原本批契约文本与版本号、回退 B2 迁移 `20260916_0016`（删除四列与三个约束，
  会丢失主题与处置留痕）、移除 B1 的驳回入口，然后重跑 `relock_contracts.py`；版本回到 `0.22.0`。

---

### 0.23.0 修订 — 新增 `activateUser`（无 CHG 编号）

- **级别**：P1 增补（新增一条管理员路径；不改既有请求体、响应体与错误语义）
- **状态**：已生效
- **动机**：P14 用户标签此前只能停用账号，停用后**没有恢复入口**：契约里 `deleteUser`
  是软停用，却没有任何"反向"操作，管理员误停用或学生复学后只能等下一次注册，页面也无法
  如实提供「启用账号」。本次补上完整闭环：停用 ⇄ 启用。
- **变更文件**：`openapi/b4.yaml`
  - 新增 `POST /api/v1/users/{user_id}/activate`（`activateUser`）：`204`；清空停用时间、
    `is_active` 恢复 `true`、`updated_at` 前进；不恢复已撤销的会话（需重新登录），
    不改历史成绩、角色与课程名单；
  - 启用**自己**返回 `409`，与 `deleteUser` 的自停用拒绝对称，避免单个管理员改自己的状态；
  - `deleteUser` 的说明删除"重新激活不在本契约"一句，改为指向 `activateUser`；
  - `UserSummary.is_active` 的说明补上两个方向的软状态变更。
- **受影响模块与需要做的改动**：**B4** 增加端点、`user.activated` 审计动作与测试；
  **B1** 重新生成类型，P14 用户行对已停用账号提供「启用账号」按钮与确认弹窗；
  **B2/B3/B5** 无改动（不消费 `UserSummary`，也不调用该端点）。
- **是否破坏兼容**：否（纯新增路径；`deleteUser` 的请求与响应未变）。
- **迁移方式**：一次性切换，不保留兼容层（无数据库结构变化，无迁移文件）。
- **验证**：`tsc`（B1）、ESLint（B1）、`pnpm api:check`、B1 全量 Vitest（48 文件 / 420 用例）、
  B4 `ruff`、`MAIN/scripts/relock_contracts.py --check` 与 `MAIN/host/tests`（7 用例）均通过；
  B4 `tests/test_users_courses.py` 在本机临时 PostgreSQL 17 实例上 **39 用例全部通过**
  （含新增的启用成功、启用自己 409、启用不存在用户 404 三条）。生产部署后的线上复核见提交说明。
- **摘要**：见五份 `contracts.lock`（由 `contract_digest()` 计算，此处不复制）
- **回滚方式**：删除 `activateUser` 段落、还原 `deleteUser` 与 `UserSummary` 的说明文字，
  移除 B1 的启用按钮与弹窗，然后重跑 `scripts/relock_contracts.py`；模块版本仍为 `0.23.0`。

---

## 0.23.0 — 成绩身份关联与时间范围导出、学生分层提示（CHG-0030）

- **级别**：P2 语义（成绩读/导出参数扩展 + 两条学生提示 operation + 一张新表）
- **状态**：已生效
- **变更文件**：
  - `openapi/b2.yaml`：`listGrades` / `exportGrades` 新增 `from` / `to` / `evaluation_run_id`，
    `exportGrades` 新增 `columns`；`GradeRow` 新增 `security_status`；新增
    `GET/POST /api/v1/evaluation-runs/{evaluation_run_id}/learning-hints` 与
    `LearningHintStep` / `LearningHintsResponse`。
  - `openapi/common.yaml`、`openapi/b3.yaml`、`openapi/b4.yaml`、`openapi/b5.yaml`、
    `asyncapi/events.yaml`：`info.version` 同步升至 `0.23.0`（内容未变）。
- **不变的部分**：权威分数、逐项证据、`result_digest`、绑定摘要、导出汇总规则、评测沙箱路径；
  提示不是分数依据，评语/参考分仍走独立轨。
- **影响的模块**：B2（实现 + 迁移 `20260915_0016`）、B1（P10/P11 消费）、B3（`learning-context`
  已在 `0.18.0` 提供，本批只消费、不改契约）、B4（无改动，`listEnrollments` 已有 `student_id`）。
- **摘要**：由 `checks.py` 计算。
- **回滚方式**：还原本批契约文本与版本号，删除 `b2.evaluation_learning_hints` 迁移
  （`downgrade` 只删本表），撤回两条 learning-hints operation 与 grades 新参数，然后重跑
  `relock_contracts.py`；版本回到 `0.18.0`。

**详细裁决**：[CHG-0030](../docs/contracts/changes/CHG-0030-grades-identity-export-learning-hints.md)
## 0.26.0 — 题目质量汇总的独立作答人数

- **级别**：P2（新增只读计数字段）
- **状态**：已生效
- **动机**：质量页需要区分"20 次提交来自 2 个学生"与"20 次提交来自 20 个学生"；
  只给 `attempt_count` 会把重复提交误读成覆盖人数。
- **新增字段**：`EvaluationQualitySummary.answerer_count`（distinct student_id 的计数，仍不返回任何标识）。
- **影响模块**：B2（聚合查询）、B1（质量页五卡片中的「作答人数」）；B3/B4/B5 无行为改动，仅锁与版本同步。
- **兼容性**：新增 required 字段，旧客户端会忽略；不删除、不改语义。
- **验证**：B2 `test_quality_summary_aggregates_per_case_and_per_rule` 断言两个学生 = 2；契约一致性用例通过。
- **回滚方式**：移除字段与聚合读数，版本回到 `0.25.0`，重跑 `relock_contracts.py`。

---

## 0.25.0 — 隔离区匹配用户、暂存与标记作废

- **级别**：P1 增补（新增 2 个 operation 与 4 个视图字段）
- **状态**：已生效
- **动机**：0.23.0 的复核只能"记录决定"（归属/驳回），不能把隔离邮件真正变成学生的提交；
  老师处置后仍然要手工补交。本次补齐闭环：选学生 + 课程 + 课序 + 作业题目版本后，服务端按
  隔离记录里的邮箱位置重新取回原邮件、重跑附件闸门，并走与自动收信相同的 `persist` 生成提交。
  同时增加"暂存"（先放着）与"标记作废"（垃圾/错发）两个状态。
- **变更文件**：
  - `openapi/b2.yaml`：`IntakeQuarantineView` 增加 `resolved_submission_id`/`held`/`held_at`/
    `held_by`；新增 `setIntakeQuarantineHold` 与 `completeIntakeQuarantine`；列表增加 `held` 过滤；
    `resolution` 增加 `completed`。
  - 六份契约 `info.version`、五份 `contracts.lock`、模块清单同步到 `0.25.0`。
- **受影响模块**：
  - **B2**：迁移 `20261029_0019`（四列 + 处置/暂存约束）；`complete` 回邮箱取原始报文并生成提交，
    checkpoint 同事务改为 `processed`；`hold` 记录暂存人与时间；`dismiss` 作为"标记作废"。
  - **B1**：生成类型；复核页增加"返回作业"、管理员待处理红点、状态筛选（待处理/暂存/已处理）、
    匹配用户弹窗（课程 + 作业 + 题目版本 + 本班学生）、暂存/恢复、标记作废。
  - **B3/B4/B5**：无行为改动，仅锁与版本同步。
- **是否破坏兼容**：否（新增字段/操作；旧 `resolve` 仍保留，语义为 legacy attribution）。
- **迁移方式**：纯加列；历史行 `held=false`、`resolved_submission_id=NULL`，不回填。
- **前置条件**：`complete` 需要本部署配置邮件入口（`B2_IMAP_*`）；没有配置时明确 `503`，
  不从客户端/缓存补附件字节。
- **验证**：见提交说明；真实 PostgreSQL 迁移与 B2 接口用例、B1 组件用例与构建均在本机执行。
- **摘要**：见五份 `contracts.lock`（由官方 relock 脚本计算）。
- **回滚方式**：还原契约与版本、回退迁移 `20261029_0019`、移除 B1 的匹配/暂存/作废入口，
  重跑 `relock_contracts.py`；版本回到 `0.24.0`。

---

## 记录模板（后续变更复制此块）

```md
## 0.24.0 - 邮件收信的身份查询（B4 内部端点）

- **级别**：P1（新增 operation）
- **状态**：已生效
- **动机**：学生用邮件交作业时，B2 只知道发件人地址；把地址变成账号是 B4 的事实
  （`b4.users.email`），而模块之间不跨 schema 读表。此前只能靠一张要求四个 UUID 的手工匹配表，
  每换一次作业就要改表，实际不可维护。
- **新增 operation**：`lookupIdentityByEmail`（`GET /api/v1/internal/identities/by-email`），
  以 `serviceToken` 鉴权，返回账号 id / 用户名 / 姓名 / 学号 / 角色，**不回显邮箱地址**。
- **安全**：它回答的是"任意地址属于哪个账号"，正是枚举攻击想要的，因此只允许预共享服务凭证
  访问；未配置 `B4_SERVICE_TOKEN` 时该端点关闭，而不是退化成"谁都能查"。地址不存在返回 404，
  B2 据此把邮件放进隔离区。
- **影响模块**：B4（实现与配置）、B2（收信匹配的调用方）

## <版本> — <标题>（CHG-<序号>）

- 级别：P1 增补 / P2 语义 / P3 破坏
- 状态：提议 / 已生效 / 已回滚
- 动机：<要解决的真实问题；不接受"顺手改一下">
- 变更文件：<逐个列出>
- 受影响模块与需要做的改动：B1 … / B2 … / B3 … / B4 …
- 是否破坏兼容：是 / 否
- 迁移方式：<一次性切换；不保留兼容层>
- 示例变更：<前后对比>
- 验证：<执行了哪些命令、结果如何>
- 摘要：<由检查工具计算后填入 contracts.lock，不在此复制>
- 回滚方式：<具体步骤>
```
