# Prospector 客户端下载入口

## 范围

Navigator 在 `8795` 同源提供独立的 Prospector Windows 客户端下载页。该入口不读取运价业务库，不要求 Navigator 产品准入，也不替代 Prospector 自动更新服务。

公开读取路由：

- `GET /download`：下载页面。
- `GET /api/downloads/prospector/latest`：当前稳定版清单。
- `GET /downloads/prospector/<fileName>`：当前清单登记的安装包。
- `GET /downloads/prospector/latest.yml`：Electron 自动更新清单。
- `GET /downloads/prospector/<fileName>.blockmap`：当前安装包的增量更新索引。

文件下载只接受清单中的唯一文件名；目录穿越、旧版本文件名和未登记文件均返回 `404`。

## 运行目录

本机默认目录：

```text
Database/.runtime/downloads/prospector/
```

公司环境优先通过 Apollo/环境变量配置 `NAVIGATOR_DOWNLOADS_BASE_URL`，例如内部 OSS 或制品库目录。Navigator 从该地址读取 `latest.json`，下载请求 302 到同一目录的当前 EXE、`latest.yml` 或 blockmap。配置后发布客户端只上传四个文件，不重建 Navigator 镜像。

未配置远程地址时，才回退到本机 `NAVIGATOR_DOWNLOADS_DIR`。本地目录只用于开发和临时验证，不把安装包提交进 Git，也不把历史版本打进 Docker 镜像。

## 清单

`latest.json` 由 Prospector 发布脚本生成；`latest.yml` 与 blockmap 由 electron-builder 生成。页面和自动更新清单每次请求重新读取文件，因此替换当前发布物不需要改 Navigator 代码。字段和最小示例见 `download-manifest.example.json`。

接口统一返回 `{ok,data|error}`。清单缺失返回 `ok:false,code:not_found`；清单损坏、文件大小不一致或签名状态无效返回 `ok:false,code:unavailable`。

## 发布

在 Prospector 仓库生成安装包后，将当前安装包、blockmap、`latest.json` 和 `latest.yml` 上传到 `NAVIGATOR_DOWNLOADS_BASE_URL` 指向的目录。远程目录只保留当前版本；历史版本由对象存储生命周期或制品库策略管理，不进入源码仓库。

本机开发时可放入：

```text
Database/.runtime/downloads/prospector/
```

本机发布目录可直接用：

```powershell
npm.cmd run package:formal -- -DownloadsRoot "C:/Users/YQN/Documents/正式版运价库/运价项目/Database/.runtime/downloads/prospector"
```

脚本不会发布到公网、不会部署生产库，也不会删除历史安装包。正式上传前必须保证四个文件属于同一版本。

## 边界

- 下载页公开只读，当前不校验 Prospector 产品权限。
- 安装包签名状态必须如实写入清单；当前页面不展示签名标签，发布与审计仍以清单字段为准。
- Navigator 作为正式自动更新源时，必须同时发布 `latest.yml`、blockmap 和清单登记的 EXE，不能只替换下载页。

