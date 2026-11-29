# fork2 开发机部署与验收

这个目录保存55/54开发环境的部署步骤和检查。适用Ubuntu 24.04、systemd、KVM、`/srv/fork2`专属部署，默认64通用槽、8路准备。不是通用生产安装器；复制的配置引用相同的`/home/hong`目录布局，迁往其他账户应先审查这些路径。所有脚本以参数指定目标，不包含密码、私钥、API token或测试数据。

## 迁移运行环境

1. 同步源码、Go/Rust工具链、依赖缓存和SDK。不要使用全局 `--exclude='*/target'` 或 `--exclude='*/credentials'`：依赖源码本身有这些目录。只排除具体仓库的构建输出及明确的凭据文件。
2. 在参考机器执行 `sudo python3 runtime_bundle.py --output /安全目录/runtime-reference.tgz`。归档权限0600；其中包含解密配置和其他秘密，必须通过认证SSH传输，不能进入Git。脚本枚举每个unit及其完整`.d`目录；缺少共享runner、模板策略或core-scheduling准备时拒绝导出。
3. 把归档放到工作目录`incoming/runtime-reference.tgz`，另行复制不可变的`publications/`和文件后端`store/`到`incoming/`。不能复制活跃数据库、运行中实例目录或正在写入的数据库后端。先核对源配置的存储后端。
4. 目标需安装构建依赖、`xfsprogs`、`erofs-utils`、`nftables`、`openssl`、`python3-cryptography`，准备SDK虚拟环境并配置KVM权限。运行：

```sh
sudo python3 install_runtime.py --work-dir /home/hong/codex-work/fork2-setup --cpu-policy performance \
  --python /home/hong/src/research/python-latest-55/venv/bin/python
```

安装器只接受新部署，已有`/srv/fork2`会拒绝覆盖；创建512 GiB稀疏XFS卷，沿用加密镜像所需密钥，但生成新的API身份与控制面状态。不要对已有服务运行它。导出的源码/工具链和SDK目录应先逐项核对，不依靠归档中的旧状态。

5. 使用orchestrator的`scripts/image-template/prepare.py`生成镜像目录，再用`activate_catalogs.py`激活。模板准备只采用通用文件预读，不运行Python等应用。池始终通用，不按镜像另建VM池。空闲部署激活后，确保代理重新完成注册；活跃部署不得自动重启。
6. 安装器要求明确选择`--cpu-policy performance`或`preserve`，选择前者时自动安装可回退的CPU policy unit。已有部署单独选择CPU策略：`sudo python3 cpu_policy.py performance`。这是整机调频策略，可能增加功耗，不能当成局部服务设置。用`restore`恢复备份；需要开机保持时创建专属oneshot unit，在fork2服务之前执行已安装且root所有的脚本。网络安装不隐式修改此策略。
7. 运行下面的部署后检查，再用原benchmark脚本跑1次warmup和50次正式样本；Ready与print都从创建请求开始，前者为shell随机标识，后者为新启动解释器的随机标识。保存准备成本和测量结果。共享控制器运行不代表槽位确实使用它，必须检查runner的有效ExecStart与环境。

## 118/200直连入口

这是**评分接口** `/v1/score`，不是直接公开E2B的创建/exec API。与55相同，外部TLS入口转发到本机评分服务；评分服务创建沙箱、执行请求中的脚本、删除沙箱。保留应用层Bearer认证。

```sh
sudo python3 install_direct.py --listen-ip 10.193.241.54 \
  --allow-client 7.150.15.118 --allow-client 7.150.11.200
```

只创建两个新unit，不重启已有fork2服务。拒绝覆盖已有配置、unit或同名nft表。独立nft表只限制指定目标IP和端口，绝不flush全机规则；Python层也检查来源IP。源IP若经NAT改变需重新明确授权，不能扩大到任意地址。TLS至少1.2，独立生成证书和token，不复用55的私钥或调用凭据。证书起始有效期预留24小时钟差，客户端仍必须核验证书和IP；不改机器时钟，不使用`-k`。

目标文件：`/etc/fork2-e05-direct/server.crt`（客户端信任证书）、`score.key`（调用token）、`network.json`（公开配置）。仅通过受信SSH向授权客户端分发证书和token，token文件权限0600。不要把服务端TLS私钥或内部backend.key发送给客户端。时序日志在`/var/lib/fork2-e05-scorer/timings.jsonl`。

在**每台允许访问的客户端**分别执行：

```sh
python3 probe_direct.py --url https://10.193.241.54:19355/v1/score \
  --ca ./server.crt --token-file ./score.key
```

探测脚本禁用本次请求的环境HTTP代理，验证TLS、未授权请求403、真实guest执行成功。不要修改客户端全局代理设置。`cleanup_confirmed`沿用评分协议，表示删除调用成功；还应在宿主检查活动实例归零与池补满，不能仅凭响应认定资源已回收。

## 部署后检查

```sh
sudo python3 postflight.py --require-performance \
  --direct-ip 10.193.241.54 \
  --allow-client 7.150.15.118 --allow-client 7.150.11.200
python3 -m unittest discover -s . -p test_deploy.py -v
```

检查为只读：服务状态；runner实际使用共享注册器；模板/制品/索引缓存环境；嵌入binary proof；控制器core cookie；64空闲槽、8路准备；镜像目录禁止预运行解释器；可选的调频状态；TLS证书、ACL和未授权拒绝。池有用户工作时不会删除它们来满足检查，而是等待或失败。仅适用于支持core scheduling的本开发机配置。

另外用真实guest检查独立写入与sync、删除一个后另一个继续运行、模板不继承写入、vCPU隔离cookie/NoNewPrivs/seccomp和私有RAM映射。每个检查应保留输出，不用“unit active”代替端到端验证。

## 54部署遗漏的回归防护

54最初漏复制`fork2-runner@.service.d`，导致每实例Go控制进程未接入共享控制器，缓存配置也未生效。修复通过完整unit drop-in导出、归档导入前断言及有效运行配置检查防止重现。加上与55相同的调频策略后，50次测试Ready中位数41.63 ms、print中位数67.87 ms；这些是部署诊断记录，不是安装器承诺值。
