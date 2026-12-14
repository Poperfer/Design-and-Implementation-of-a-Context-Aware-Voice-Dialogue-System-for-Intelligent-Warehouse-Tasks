```mermaid
graph TB
    A[用户] --> B(前端交互层<br/>Web Speech API)
    B --> C(后端服务层<br/>Flask RESTful API)
    C --> D(NLU 层<br/>规则引擎 + 领域词典)
    D --> E(对话管理层<br/>DSM 状态机)
    E --> F(数据层<br/>MySQL ORM)
    F --> G[(MySQL 数据库)]
    E --> H(业务逻辑处理)
    H --> C
    C --> B
    B --> A
    
    subgraph "前端交互层"
        B
    end
    
    subgraph "后端服务层"
        C
        H
    end
    
    subgraph "自然语言处理层"
        D
    end
    
    subgraph "对话管理层"
        E
    end
    
    subgraph "数据层"
        F
        G
    end
    
    style A fill:#f9f,stroke:#333
    style B fill:#bbf,stroke:#333
    style C fill:#bfb,stroke:#333
    style D fill:#bfb,stroke:#333
    style E fill:#ffb,stroke:#333
    style F fill:#ffb,stroke:#333
    style G fill:#ffb,stroke:#333
    style H fill:#bfb,stroke:#333
```

## 五层架构说明

### 1. 前端交互层
- **职责**: 语音采集、录音控制、结果展示
- **技术**: Web Speech API, MediaRecorder API
- **特点**: 无需安装客户端，浏览器直接使用

### 2. 后端服务层
- **职责**: 请求转发、业务逻辑处理、数据校验
- **技术**: Python Flask, RESTful API
- **接口**: 
  - `/api/asr` - 语音识别
  - `/api/nlu` - 自然语言理解
  - `/api/dialogue` - 对话管理
  - `/api/execute` - 命令执行
  - `/api/tts` - 文本转语音

### 3. 自然语言处理层 (NLU)
- **职责**: 意图识别、实体提取、文本规范化
- **技术**: 规则引擎 + 领域词典
- **核心组件**:
  - WarehouseDictionary - 仓储领域词典
  - RuleEngine - 规则匹配引擎
  - NaturalLanguageUnderstanding - NLU 主模块

### 4. 对话管理层 (DSM)
- **职责**: 上下文管理、多轮对话、指代消解
- **技术**: 对话状态机 (Dialogue State Machine)
- **状态类型**:
  - IDLE - 空闲状态
  - ASK - 追问槽位
  - CONFIRM - 确认操作
  - EXECUTE - 执行命令
  - PROMPT - 提示用户
  - COMPLETE - 完成

### 5. 数据层
- **职责**: 数据持久化、事务管理、操作审计
- **技术**: MySQL 8.0, SQLAlchemy ORM
- **核心表**:
  - products - 商品信息
  - inventory - 库存信息
  - operation_logs - 操作日志

## 数据流链路

```
用户语音 → 前端采集 → 后端 ASR → 文本
  → NLU 解析 → 结构化指令 → DSM 上下文处理
  → 数据库操作 → 结果返回 → TTS 语音反馈
```

## 核心创新点

1. **轻量级规则引擎**: 无需大规模语料训练，开发成本低
2. **上下文感知能力**: 支持多轮对话、指代消解、任务延续
3. **仓储领域专业化**: 内置行业术语词典，适配业务场景
4. **透明可解释**: 规则驱动，决策过程清晰可追溯