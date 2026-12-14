# 智能仓储语音对话系统 API 文档

## 1. 概述

本文档详细描述了智能仓储语音对话系统的 API 接口设计，包括接口路径、请求方法、参数说明、返回值格式等信息。系统采用 RESTful API 设计风格，提供了完整的语音交互、仓储操作和系统管理功能。

## 2. 基础信息

- **服务地址**：`http://127.0.0.1:5000`
- **API 版本**：v1.0
- **认证方式**：Session 认证
- **Content-Type**：`application/json`

## 3. 语音交互相关接口

### 3.1 语音识别接口（ASR）

**接口路径**：`/api/asr`
**请求方法**：`POST`
**功能描述**：接收音频文件，调用百度 ASR 服务转换为文本

**请求参数**：
- `audio`：音频文件（FormData）

**返回格式**：
```json
{
  "success": true,
  "text": "识别的文本内容"
}
```

### 3.2 语音合成接口（TTS）

**接口路径**：`/api/tts`
**请求方法**：`POST`
**功能描述**：将文本转换为语音，返回音频数据

**请求参数**：
- `text`：待合成的文本
- `per`：语音类型（可选，默认 4）
- `spd`：语速（可选，默认 5）
- `pit`：音调（可选，默认 5）
- `vol`：音量（可选，默认 5）

**返回格式**：
```json
{
  "success": true,
  "audio_data": "base64 编码的音频数据",
  "audio_format": "mp3"
}
```

### 3.3 自然语言理解接口（NLU）

**接口路径**：`/api/nlu`
**请求方法**：`POST`
**功能描述**：解析文本指令，提取意图和实体

**请求参数**：
- `text`：待解析的文本

**返回格式**：
```json
{
  "intent": "意图名称",
  "entities": {
    "product_name": "商品名称",
    "quantity": 数量
  },
  "confidence": 0.95,
  "original_text": "原始文本"
}
```

### 3.4 批量指令解析接口

**接口路径**：`/api/nlu/batch`
**请求方法**：`POST`
**功能描述**：解析批量指令，如"A、B商品各出库5件"

**请求参数**：
- `text`：待解析的文本

**返回格式**：
```json
{
  "success": true,
  "operations": [
    {
      "intent": "意图名称",
      "entities": {
        "product_name": "商品名称",
        "quantity": 数量
      }
    }
  ]
}
```

### 3.5 规则测试接口

**接口路径**：`/api/nlu/test`
**请求方法**：`POST`
**功能描述**：测试 NLU 规则，返回详细的匹配信息

**请求参数**：
- `text`：待测试的文本

**返回格式**：
```json
{
  "success": true,
  "original_text": "原始文本",
  "processed_text": "处理后的文本",
  "intent": "意图名称",
  "confidence": 0.95,
  "entities": {},
  "matched_rules": [
    {
      "pattern": "规则模式",
      "intent": "意图名称",
      "match_type": "匹配类型"
    }
  ]
}
```

## 4. 对话管理相关接口

### 4.1 对话管理接口

**接口路径**：`/api/dialogue`
**请求方法**：`POST`
**功能描述**：处理多轮对话，维护上下文状态

**请求参数**：
- `intent`：意图名称
- `entities`：实体信息
- `original_text`：原始文本
- `warehouse_id`：仓库 ID

**返回格式**：
```json
{
  "text": "系统响应文本",
  "action": "操作类型",
  "intent": "意图名称",
  "context": {
    "scene": "场景名称",
    "slots": {}
  }
}
```

### 4.2 获取上下文状态接口

**接口路径**：`/api/context`
**请求方法**：`GET`
**功能描述**：获取当前对话上下文状态

**返回格式**：
```json
{
  "success": true,
  "dialog_state": "对话状态",
  "dialog_turn": 对话轮次,
  "current_intent": "当前意图",
  "scene": "场景名称",
  "slots": {},
  "context_entities": {},
  "context_chain": [],
  "recent_entities": [],
  "context_summary": "上下文摘要"
}
```

### 4.3 重置上下文状态接口

**接口路径**：`/api/context/reset`
**请求方法**：`POST`
**功能描述**：重置对话上下文状态

**返回格式**：
```json
{
  "success": true,
  "message": "上下文状态已重置"
}
```

### 4.4 更新操作链条接口

**接口路径**：`/api/context/update_chain`
**请求方法**：`POST`
**功能描述**：更新操作链条（context_chain）

**请求参数**：
- `intent`：意图名称
- `slots`：槽位信息
- `result`：操作结果
- `warehouse_id`：仓库 ID

**返回格式**：
```json
{
  "success": true,
  "message": "操作链条已更新",
  "updated_context": {
    "dialog_state": "对话状态",
    "dialog_turn": 对话轮次,
    "context_chain": [],
    "current_intent": "当前意图",
    "slots": {},
    "scene": "场景名称",
    "current_warehouse_id": 仓库 ID
  }
}
```

## 5. 仓储操作相关接口

### 5.1 命令执行接口

**接口路径**：`/api/execute`
**请求方法**：`POST`
**功能描述**：根据意图和槽位执行数据库操作

**请求参数**：
- `intent`：意图名称
- `slots`：槽位信息
- `operator`：操作人
- `role`：角色
- `original_text`：原始文本
- `warehouse_id`：仓库 ID

**返回格式**：
```json
{
  "success": true,
  "message": "操作成功",
  "data": {},
  "execution_summary": {
    "intent": "意图名称",
    "operator": "操作人",
    "timestamp": "时间戳",
    "warehouse_id": 仓库 ID
  }
}
```

### 5.2 库存查询接口

**接口路径**：`/api/inventory`
**请求方法**：`GET`
**功能描述**：查询库存信息

**请求参数**：
- `username`：用户名
- `role`：角色
- `warehouse_id`：仓库 ID（可选）
- `keyword`：搜索关键词（可选）

**返回格式**：
```json
{
  "success": true,
  "data": [
    {
      "id": 库存 ID,
      "name": "商品名称",
      "quantity": 数量,
      "location": "货位",
      "unit": "单位",
      "category": "类别"
    }
  ],
  "count": 记录数,
  "message": "查询成功"
}
```

### 5.3 库存预警接口

**接口路径**：`/api/inventory/alerts`
**请求方法**：`GET`
**功能描述**：获取库存预警信息

**返回格式**：
```json
{
  "success": true,
  "low_stock": [
    {
      "id": 库存 ID,
      "name": "商品名称",
      "quantity": 数量,
      "threshold": 阈值
    }
  ],
  "expiring_soon": [
    {
      "id": 库存 ID,
      "name": "商品名称",
      "expiry_date": "过期日期",
      "days_left": 剩余天数
    }
  ]
}
```

### 5.4 库存列表接口

**接口路径**：`/api/inventory/list`
**请求方法**：`GET`
**功能描述**：获取库存列表

**请求参数**：
- `user_id`：用户 ID
- `keyword`：搜索关键词（可选）
- `category`：类别（可选）

**返回格式**：
```json
{
  "success": true,
  "data": [
    {
      "id": 库存 ID,
      "name": "商品名称",
      "quantity": 数量,
      "location": "货位",
      "unit": "单位",
      "category": "类别"
    }
  ]
}
```

### 5.5 库存搜索接口

**接口路径**：`/api/inventory/search`
**请求方法**：`GET`
**功能描述**：搜索库存

**请求参数**：
- `keyword`：搜索关键词

**返回格式**：
```json
{
  "success": true,
  "data": [
    {
      "id": 库存 ID,
      "name": "商品名称",
      "quantity": 数量,
      "location": "货位"
    }
  ]
}
```

### 5.6 库存看板接口

**接口路径**：`/api/inventory/dashboard`
**请求方法**：`GET`
**功能描述**：获取库存看板数据

**请求参数**：
- `user_id`：用户 ID

**返回格式**：
```json
{
  "success": true,
  "stats": {
    "total_products": 商品种类数,
    "total_quantity": 总数量,
    "total_locations": 总库位数,
    "alert_count": 预警数量
  },
  "age_alerts": [
    {
      "name": "商品名称",
      "age_days": 库龄天数,
      "quantity": 数量
    }
  ]
}
```

## 6. 用户管理相关接口

### 6.1 用户登录接口

**接口路径**：`/api/login`
**请求方法**：`POST`
**功能描述**：用户登录

**请求参数**：
- `username`：用户名
- `password`：密码
- `captcha`：验证码

**返回格式**：
```json
{
  "success": true,
  "message": "登录成功",
  "user": {
    "id": 用户 ID,
    "username": "用户名",
    "full_name": "姓名",
    "role": "角色",
    "low_stock_threshold": 低库存阈值,
    "expiry_threshold_days": 保质期预警天数,
    "warehouse_id": 仓库 ID
  },
  "token": "token"
}
```

### 6.2 用户设置接口

**接口路径**：`/api/user/settings`
**请求方法**：`POST`
**功能描述**：保存用户设置

**请求参数**：
- `user_id`：用户 ID
- `low_stock_threshold`：低库存阈值
- `expiry_warning_days`：保质期预警天数
- `default_warehouse_id`：默认仓库 ID

**返回格式**：
```json
{
  "success": true,
  "message": "设置已保存"
}
```

### 6.3 修改密码接口

**接口路径**：`/api/user/change_password`
**请求方法**：`POST`
**功能描述**：修改用户密码

**请求参数**：
- `user_id`：用户 ID
- `current_password`：当前密码
- `new_password`：新密码

**返回格式**：
```json
{
  "success": true,
  "message": "密码修改成功，请重新登录"
}
```

### 6.4 预警阈值接口

**接口路径**：`/api/user/alert-thresholds`
**请求方法**：`GET`, `POST`
**功能描述**：获取或设置预警阈值

**请求参数**：
- `user_id`：用户 ID
- `low_stock_threshold`：低库存阈值
- `expiry_threshold_days`：保质期预警天数

**返回格式**：
```json
{
  "success": true,
  "message": "设置已保存"
}
```

## 7. 系统管理相关接口

### 7.1 健康检查接口

**接口路径**：`/api/health`
**请求方法**：`GET`
**功能描述**：检查系统健康状态

**返回格式**：
```json
{
  "status": "ok",
  "timestamp": "时间戳",
  "service": "Warehouse Voice System",
  "qianfan_llm": "LLM 状态"
}
```

### 7.2 操作日志接口

**接口路径**：`/api/operation_logs`
**请求方法**：`GET`
**功能描述**：获取操作日志

**返回格式**：
```json
{
  "success": true,
  "logs": [
    {
      "id": 日志 ID,
      "operation_type": "操作类型",
      "voice_command": "语音指令",
      "parsed_intent": "解析的意图",
      "parsed_entities": "解析的实体",
      "executed_by": "操作人",
      "result": "操作结果",
      "created_at": "创建时间"
    }
  ]
}
```

### 7.3 规则列表接口

**接口路径**：`/api/rules`
**请求方法**：`GET`
**功能描述**：获取规则列表

**返回格式**：
```json
{
  "success": true,
  "intent_rules": [
    {
      "id": 规则 ID,
      "pattern": "规则模式",
      "intent": "意图名称",
      "type": "intent"
    }
  ],
  "entity_rules": [
    {
      "type": "entity",
      "entity_type": "实体类型",
      "pattern": "规则模式"
    }
  ],
  "total_intent_rules": 意图规则数量,
  "total_entity_rules": 实体规则数量
}
```

### 7.4 验证码接口

**接口路径**：`/api/captcha`
**请求方法**：`GET`
**功能描述**：获取验证码

**返回格式**：
- 图片数据

### 7.5 验证码验证接口

**接口路径**：`/api/captcha/verify`
**请求方法**：`POST`
**功能描述**：验证验证码

**请求参数**：
- `captcha_id`：验证码 ID
- `captcha_text`：验证码文本

**返回格式**：
```json
{
  "success": true,
  "message": "验证码验证成功"
}
```

## 8. 错误处理

系统采用统一的错误处理机制，返回格式如下：

```json
{
  "success": false,
  "error_type": "错误类型",
  "message": "错误消息",
  "suggestion": "建议（可选）"
}
```

常见错误类型：
- `insufficient_stock`：库存不足
- `product_not_found`：商品不存在
- `invalid_operation`：无效操作
- `permission_denied`：权限不足
- `location_conflict`：货位冲突
- `system_error`：系统错误

## 9. 示例请求

### 9.1 语音识别示例

```bash
curl -X POST http://127.0.0.1:5000/api/asr \
  -F "audio=@recording.wav"
```

### 9.2 自然语言理解示例

```bash
curl -X POST http://127.0.0.1:5000/api/nlu \
  -H "Content-Type: application/json" \
  -d '{"text": "入库苹果 10 箱"}'
```

### 9.3 命令执行示例

```bash
curl -X POST http://127.0.0.1:5000/api/execute \
  -H "Content-Type: application/json" \
  -d '{
    "intent": "add",
    "slots": {
      "product_name": "苹果",
      "quantity": 10
    },
    "operator": "admin",
    "role": "ROLE_ADMIN",
    "original_text": "入库苹果 10 箱",
    "warehouse_id": 1
  }'
```

## 10. 总结

本 API 文档详细描述了智能仓储语音对话系统的所有接口，包括语音交互、对话管理、仓储操作、用户管理和系统管理等功能。系统采用 RESTful API 设计风格，提供了完整的接口文档，方便前端开发和系统集成。