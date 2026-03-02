# 贡献指南

## 分支策略

- `main`：生产稳定版本
- `develop`：开发集成分支
- `feature/xxx`：功能开发分支
- `fix/xxx`：Bug 修复分支

## 开发流程

1. 从 `develop` 创建 feature 分支
2. 开发完成后提 PR 到 `develop`
3. 代码审查通过后合并
4. 定期从 `develop` 合并到 `main` 发版

## 提交规范

```
feat: 新功能
fix: Bug 修复
docs: 文档更新
refactor: 代码重构
test: 测试相关
chore: 构建/工具变更
```

## 本地开发

```bash
cd gateway
pip install -r requirements.txt
uvicorn app.main:app --reload
```
