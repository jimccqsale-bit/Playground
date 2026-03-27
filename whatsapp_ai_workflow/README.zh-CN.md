# WhatsApp AI 筛选工作流

这套方案是给 `YZ Spare Parts` 做的 `V1` 版本，目标只有三件事：

1. 根据 `WhatsApp` 号码前缀和消息内容初判国家/语言。
2. 用对应语言做简短回复并筛选潜在客户。
3. 把线索整理成结构化字段，方便后面接 `Google Sheets` 或 CRM。

这版刻意做得保守：

- AI 不报价
- AI 不承诺交期
- AI 不确认技术兼容性
- AI 只负责简短沟通和筛选

## 文件清单

- [n8n/whatsapp_lead_screener_core.json](/Users/a93775/Documents/Playground/whatsapp_ai_workflow/n8n/whatsapp_lead_screener_core.json)
  `n8n` 可导入核心工作流，包含 `WhatsApp Trigger -> 区号识别 -> OpenAI 分类 -> 输出结构化字段 -> 自动回复`
- [prompts/lead_screener_system_prompt.txt](/Users/a93775/Documents/Playground/whatsapp_ai_workflow/prompts/lead_screener_system_prompt.txt)
  AI 系统提示词
- [content/reply_templates.json](/Users/a93775/Documents/Playground/whatsapp_ai_workflow/content/reply_templates.json)
  7 种语言的回复模板
- [data/language_prefix_rules.json](/Users/a93775/Documents/Playground/whatsapp_ai_workflow/data/language_prefix_rules.json)
  区号和语言初判规则
- [data/lead_capture_template.csv](/Users/a93775/Documents/Playground/whatsapp_ai_workflow/data/lead_capture_template.csv)
  `Google Sheets` 表头模板

## 推荐架构

`Meta WhatsApp Cloud API -> n8n -> OpenAI -> WhatsApp 回消息`

可选再加一层：

`Meta WhatsApp Cloud API -> n8n -> OpenAI -> Google Sheets/CRM -> WhatsApp 回消息`

## 先做什么

先把核心工作流跑起来，不要一开始就追求全自动。

### 第 1 步：准备账号

你需要有：

- `Meta Developer App`
- 开通好的 `WhatsApp Business Platform / Cloud API`
- 一个 `n8n` 账号
- 一个 `OpenAI API key`

### 第 2 步：在 n8n 建 3 个凭据

1. `WhatsApp OAuth account`
   用给 `WhatsApp Trigger` 节点
2. `WhatsApp account`
   用给 `WhatsApp Business Cloud` 发消息节点
3. `OpenAi account`
   用给 `OpenAI` 节点

如果你用的凭据名称不同，也没关系，导入后重新绑定即可。

### 第 3 步：导入工作流

导入：

- [n8n/whatsapp_lead_screener_core.json](/Users/a93775/Documents/Playground/whatsapp_ai_workflow/n8n/whatsapp_lead_screener_core.json)

导入后做这 4 件事：

1. 打开 `WhatsApp Trigger` 节点，绑定你的 `WhatsApp OAuth` 凭据
2. 打开 `OpenAI - Screen Lead` 节点，绑定你的 `OpenAI` 凭据
3. 打开 `WhatsApp Business Cloud - Send Reply` 节点，绑定你的 `WhatsApp account`
4. 确认 `phoneNumberId` 正确

### 第 4 步：把 Meta webhook 指到 n8n

用 `WhatsApp Trigger` 生产环境 URL，不要来回切测试 URL 和生产 URL。  
`WhatsApp` 每个 app 只能有一个 webhook 注册地址。

### 第 5 步：先测试 3 条消息

建议你用不同号码各测一次：

1. 巴西号码，发葡语
2. 西语国家号码，发西语
3. 中东/俄语区号码，发阿拉伯语或俄语

## 这个工作流现在会做什么

### 输入

从 `WhatsApp` 收到一条新消息

### 处理

1. 取到 `wa_id`
2. 根据号码前缀初判：
   - 国家
   - 默认语言
3. 根据消息脚本和关键词二次判断语言
4. 调用 `OpenAI`
5. 输出结构化字段：
   - `language`
   - `country`
   - `company_name`
   - `buyer_type`
   - `product`
   - `oem_or_photo`
   - `quantity`
   - `lead_status`
   - `reply_text`
6. 自动发回 `reply_text`

### 输出

潜在客户分为 3 类：

- `qualified`
- `need_more_info`
- `low_quality`

## 怎么接 Google Sheets

这套核心工作流最后有一个 `Build Lead Row` 节点。  
它已经把适合写进表格的字段整理好了。

你只需要在 `Build Lead Row` 后面加一个 `Google Sheets` 节点：

1. Resource: `Sheet Within Document`
2. Operation: `Append Row`
3. Mapping Column Mode: `Map Automatically`
4. Sheet 表头直接用：
   [data/lead_capture_template.csv](/Users/a93775/Documents/Playground/whatsapp_ai_workflow/data/lead_capture_template.csv)

如果表头和 `Build Lead Row` 输出字段一致，`n8n` 会自动映射。

## 语言策略

支持的回复语言：

- 阿拉伯语 `ar`
- 英语 `en`
- 俄语 `ru`
- 哈萨克语 `kk`
- 吉尔吉斯语 `ky`
- 西班牙语 `es`
- 葡萄牙语 `pt`

策略是：

1. 先按号码前缀猜语言
2. 再按消息文字脚本和关键词修正语言
3. AI 始终用最可能的本地语言回复

## 你后面最值得加的两项

### 1. 合格客户通知你

在 `Build Lead Row` 后面加一个 `IF` 节点：

- 如果 `lead_status == qualified`
- 再发一条通知到你的邮箱或 Telegram

### 2. 加按钮式语言确认

如果你想更稳，可以把第一条回复改成语言确认按钮：

- `Arabic`
- `English`
- `Русский`

或者按市场拆成：

- `Español`
- `Português`
- `English`

## 这版的限制

这版是 `V1`，是轻量筛选流，不是完整 CRM：

- 不做图片识别
- 不做多轮会话记忆
- 不做自动报价
- 不做技术参数确认

如果你后面要升级，我建议升级顺序是：

1. 接 `Google Sheets`
2. 接 `qualified` 通知
3. 加图片识别
4. 加会话记忆

