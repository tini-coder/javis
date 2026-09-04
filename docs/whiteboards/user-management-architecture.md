# User management architecture

```mermaid
flowchart LR
    subgraph ACCESS["1. Identity & access"]
        LOGIN["Login UI\nusername + password\nHttpOnly session cookie"]
        AUTH["Auth API\nlogin · logout\nbootstrap first admin"]
        SESSION["Session\ncurrent user id\nrole + permissions\nTTL"]
        POLICY["RBAC policy\nadmin.roles\nusers.read / create\nupdate_role / delete"]
        DECIDE{"Permission\nallowed?"}
        DENY["403 + clear message"]

        LOGIN -->|credentials| AUTH
        AUTH -->|cookie → principal| SESSION
        SESSION -->|authorize| POLICY
        POLICY -->|request| DECIDE
        DECIDE -->|deny| DENY
    end

    subgraph AGENT["2. Agent turn — authenticated context"]
        ASK["User asks:\nHow many users?"]
        CONTEXT["Request context\nprincipal + permission set"]
        LLM(("LLM\nsees only\nallowed tools"))
        TOOLS["ToolRegistry\nlist_users\ncount_users\ncreate_user\nupdate_user_role\ndelete_user"]
        REPLY["Model reply:\nThere are 5 users."]

        ASK -->|message + identity| CONTEXT
        CONTEXT -->|authorized turn| LLM
        LLM -->|tool schema| TOOLS
        TOOLS -->|tool result| LLM
        LLM -->|count result| REPLY
    end

    subgraph DATA["3. Source of truth — .tini/state.db"]
        USERS["auth_users\nusername · password_hash\nrole_id · active"]
        ROLES["auth_roles\nname · permissions\nconfigured by admin UI"]
        AUDIT["auth_audit_log\nactor · action · target\nwhen · result"]
        SOFT["Soft delete\nactive = 0\nkeep history, hide from count"]

        USERS -->|role_id| ROLES
        USERS -->|record change| AUDIT
        USERS -->|delete safely| SOFT
    end

    POLICY -.->|role policy| CONTEXT
    DECIDE -->|allow| CONTEXT
    TOOLS -->|read / write| USERS
    TOOLS -->|audit every mutation| AUDIT
    SOFT -->|active users only| TOOLS
    ROLES -.->|configured by admin| POLICY

    NOTE["The model does not receive a stale user list in the system prompt.\nIt reads live state through a permission-checked tool."]
    TOOLS -.-> NOTE

    classDef input fill:#b2f2bb,stroke:#2f9e44,color:#1e1e1e
    classDef access fill:#fff,stroke:#e03131,color:#1e1e1e
    classDef decision fill:#ffc9c9,stroke:#e03131,color:#1e1e1e
    classDef agent fill:#fff,stroke:#e8590c,color:#1e1e1e
    classDef model fill:#fcc2d7,stroke:#c2255c,color:#1e1e1e
    classDef data fill:#fff,stroke:#1971c2,color:#1e1e1e
    classDef warning fill:#fff,stroke:#e03131,color:#e03131

    class LOGIN,ASK,REPLY input
    class AUTH,SESSION,POLICY,CONTEXT access
    class DECIDE,DENY warning
    class LLM model
    class TOOLS,AGENT agent
    class USERS,ROLES,AUDIT,SOFT data
    class NOTE warning
```

**Core rule:** UI mutations and chat mutations use the same service and database. The model learns the result from the tool response, while future questions query the live `auth_users` state instead of relying on memory.
