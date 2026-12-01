# fnOS Docker 启动与停机策略

fnOS 的 Docker 启动前置会重新生成配置并开启 `live-restore`。本项目采用 Docker 原生优雅停机：容器随引擎正常停止，再按各自重启策略恢复。单独维护 Docker 也会短暂停止应用。

部署文件对应关系：

| 源文件 | 宿主目标 |
| --- | --- |
| `company_docker_policy.py` | `/usr/local/lib/company-docker-policy/apply.py` |
| `60-company-boot-timeout.conf` | `/etc/systemd/system/docker.service.d/60-company-boot-timeout.conf` |
| `65-company-graceful-stop.conf` | `/etc/systemd/system/docker.service.d/65-company-graceful-stop.conf` |

策略脚本使用宿主 Python 3.9 及以上版本，文件与父目录须归 root 所有，不能由组或其他用户写入。65 号配置保留厂商完整前置步骤，在其后追加脚本；清空原自定义 `ExecStop`，由 Docker 完成正常停机。

脚本保留未知 JSON 字段，仅固定 `live-restore=false` 与 `shutdown-timeout=120`，使用原子替换并同步目录；配置符合要求时不写文件。异常或 symlink 会阻止启动，错误日志只含异常类型。

启动等待沿用同版本 Moby 官方 unit 的 `TimeoutStartSec=0`，等待引擎报告就绪，避免繁忙磁盘上正常初始化被固定时限终止。它不代表启动性能已改善。165 秒宿主停止窗口是本项目验证值；容器仍使用各自 `StopSignal`／`StopTimeout`，窗口应覆盖 `max(120, 最大容器 StopTimeout + 5) + 30`。没有把每个容器的等待改为 120 秒。

部署前应保存原配置及 unit，检查有效的所有 `ExecStartPre`、停止等待与容器重启策略，并完成维护窗口内的实际重启验收。`systemctl show` 可能输出多行同名 `ExecStartPre`，也可能省略空 `ExecStop`；应保留完整前置列表，并通过 typed D-Bus 属性核对空停止命令。配置热加载不等于开机持久化验收。

`company_docker_policy_test.py` 在隔离的临时 root Python 容器内验证未知字段与权限保持、无变化不写、错误配置及 symlink 拒绝。容器须使用 `network=none`，只挂载本目录到 `/input:ro` 与空测试输出到 `/output:rw`，不挂宿主 `/etc`、Docker socket 或业务资料；所需能力为 `CHOWN`、`DAC_OVERRIDE`。运行 `python3 -I -S -B /input/company_docker_policy_test.py`，退出码 0 且输出五项通过才算成功。
