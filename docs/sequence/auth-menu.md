# Đăng nhập và xem menu

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Traefik
    participant A as Auth
    participant M as Menu
    participant R as Redis
    C->>G: POST /api/auth/login
    G->>A: POST /auth/login
    A-->>C: Access token + refresh token
    C->>G: GET /api/menu/products + Bearer token
    G->>A: GET /auth/verify
    A-->>G: 200 + X-User-Id + X-User-Role
    G->>M: GET /menu/products + identity headers
    M->>R: Look up cached list
    M-->>C: 200 + products
```
