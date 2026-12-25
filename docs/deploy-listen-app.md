# listening.app 上线手册（阿里云 ECS 182.92.206.53，容器形态）

> 答什么：把对外版发布到 `listening.app.bayescode.com`（182.92.206.53）的完整操作——上代码、共享发音词库、起容器、接网关、验证、日常运维、回滚。谁读：claude 部署时照着做；owner 想看自己那几步（验收、发网址）也读这份。
> **别的应用的 agent 来这台机器部署：不读这份，读统一部署文档**——《AI-Project-Guide》的 `advanced/07-aliyun-deployment-shared-server.md`（在 `C:\Users\wzzpk\Desktop\AI-Project-Guide\`，下文简称 07；owner 2026-12-09 定，各应用上线都用它，D60。它的前身《服务器部署指南》v1.3 当天作废，focus-miao 2026-11-06 是照那份旧指南接入的）。这份是听力站自己的上线手册，只有「服务器是什么形状」「3. 网关加站点块」和红线里通用的几条对别的应用成立；其余（目录、容器名、端口、密钥、验证清单、发版记录）照抄会抄错。
> 状态：2026-10-28 随首次部署改版：机器从轻量 39.105.73.114 换到 BayesCode 统一部署机 182.92.206.53（owner 给了《服务器部署指南》，兄弟软件「羊了个词」已在这台上；`*.app.bayescode.com` 泛解析已指向它，**DNS 一条都不用加**），形态从宿主机 systemd 换成应用容器（网关统一按容器名反代）。首次部署已按本手册完成，见文末发版记录。规格出处 `specs/SPEC-009-hosted-trial.md` R10 到 R14。
> 密钥规矩：本手册**一个密钥都不含**。SSH 钥匙按 07 §八 用 `~/.ssh/tinkercode_deploy`（内容永不入库）；模型密钥用仓库根的 `api-keys.txt` 原样拷过去（600）。

> 查阅顺序。先核[三版手册](copies-and-release.md)和下方红线。已经运行的正式站日常维护看第 5 节，退版看第 6 节，查已发版本看第 7 节。第 1～3 节是初次部署背景，第 8 节只记旧机处置。部署记录中的授权只针对当次操作。

## 红线（先读）

- **上线动作**：owner 在体验版上验收（双击桌面图标「听力体验版」，或 `start-trial.bat`；8790）说「上」之后才动服务器，**发的是体验版当前停的那一版**——不是开发版最新的提交（D54、D55；SPEC-008 R12）；网址发不发出去、发给谁，发起权在 owner。邀请码只发给要上传材料的熟人（SPEC-009 R13、D53）。
- **花钱的一步**：服务器上备真材料会调百炼识别和 DeepSeek（几毛钱一集），跑之前跟 owner 说一声。
- **不碰别人的站**：这台机器跑着 TinkerCode 网关栈、羊了个词全家和 focus-miao（2026-11-06 接入）。网关 Caddyfile 改前先备份、改完先 validate 再 reload；羊了个词和别的容器一概不动。
- **compose 项目名**：我们的 compose 必须带 `name: listening`——不写会取目录名 `deploy`，和网关栈、羊了个词撞项目名，`down`/`--remove-orphans` 会把别人的容器当孤儿清掉（2026-10-28 部署时撞见，已修）。
- **内存上限**：我们的容器必须带 `mem_limit`（07 §三第 3 条），现在是 `1g`（2026-12-09 补）。依据是实测：网站程序平时 100MB 左右，备课最重时约 350MB（程序自己再涨 100 多 MB＋切音频的小工具最重 127MB）。有上限，超了只掐我们这一个容器、自动重起；没有上限，一次漏内存会拖死整机、连门卫一起。
- 服务器上这些永不入库、不外发：`api-keys.txt`、`server-config.json`、`server-data/`（各家资料库＋公共课库）。**各家账号里的材料不进公共库**（R14 红线）。**邀请码也不写进仓库里任何文件**：仓库是公开的（D51），2026-10-28 那次把邀请码明文记进了交接文档，2026-11-02 换了码。
- 这台机器的规矩正本是统一部署文档 07（《AI-Project-Guide》`advanced/07-aliyun-deployment-shared-server.md`，owner 本机、没有远端）。它含服务器地址与凭据**位置**，**不得复制进本仓或任何别的仓库、不得外传**。旧的《服务器部署指南》v1.3 和本仓 `docs/refs/服务器部署指南.md` 快照 2026-12-09 已作废，那两处只留一行指针；本文只写我们这一摊。

## 服务器是什么形状（和 39.105.73.114 不同在哪）

- 一台 ECS 跑 BayesCode 全部应用：**网关 Caddy 是容器 `deploy-caddy-1`**（宿主机配置 `/opt/tinkercode/deploy/Caddyfile` 只读挂进去，占 80/443，证书全自动），各应用容器挂 `deploy_default` 网络，网关按**容器名**反代。
- 我们没有静态容器：整站都要过会话门、音频带账号指路，拆静态层会绕过权限——就一个应用容器 `listeningapp`（镜像 `listening-app:<git短sha>`，跑 `serve.py --hosted`）。
- 共享发音词库根 `/opt/bayescode/audio/`（指南 §4.1）：`base/google_en-GB/`（5 万真人英音，和羊了个词同源）＋ `apps/<应用>/`（各应用补库）。我们备课拷词只读 base 层，挂进容器 `/opt/WordsAudio/google_en-GB`；词典里没有的词点的时候百炼现读、存课里，不写词库。
- 密钥和配置不进镜像（`.dockerignore` 挡着）：宿主机 `/opt/listening/` 下的 `api-keys.txt`、`server-config.json` 以单文件只读挂进容器。

## 1. 上代码、密钥、公共课库

```bash
# 代码（Git Bash；必须带 -c core.autocrlf=false，不然换行变 CRLF 在 Linux 出鬼）
git -c core.autocrlf=false archive --format=tar HEAD \
  | ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 "mkdir -p /opt/listening && tar -x -C /opt/listening"
git ls-tree -r HEAD --name-only | wc -l     # 两边数一样才对
ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 "cd /opt/listening && find . -type f | wc -l"

# 密钥和配置（先放好再起容器——宿主机没有这个文件的话 Docker 会建出同名目录）
scp -i ~/.ssh/tinkercode_deploy api-keys.txt root@182.92.206.53:/opt/listening/
ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53   # 照 deploy/server-config.example.json 写
  #   server-config.json：invite 真邀请码、bind 必须 "0.0.0.0"（容器网络）、secure_cookie true
  chmod 600 /opt/listening/api-keys.txt /opt/listening/server-config.json
  mkdir -p /opt/listening/server-data/shared /opt/listening/materials /opt/listening/lessons

# 公共课库（访客听的就是它，只放 owner 拍板可公开的课，R14/D51）
cd server-data/shared && tar -cf - lessons \
  | ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 "tar -x -f - -C /opt/listening/server-data/shared"
```

发音词典**不用传**：服务器上已有（羊了个词先铺的），第一次部署时已按指南 §4.1 落位共享根：
`cp -al /opt/sheep-and-word/audio/google_en-GB /opt/bayescode/audio/base/google_en-GB`（硬链接，不占新空间）。

## 2. 建镜像、起容器

```bash
ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53
cd /opt/listening
docker build -f deploy/Dockerfile -t listening-app:<开发机的 git 短 sha> .   # 服务器上没有 git；例 listening-app:934f5488
sed -i "s/:TAG/:<同一个sha>/" deploy/docker-compose.yml
docker compose -f deploy/docker-compose.yml config --quiet   # 配置没毛病再起
docker compose -f deploy/docker-compose.yml up -d
docker ps --filter name=listeningapp     # Up 才算数
# 内部烟测（网关容器按容器名来连，模拟将来网关走的路）：
docker exec deploy-caddy-1 wget -qO- http://listeningapp:8790/api/version   # "copy":"hosted"
```

镜像是代码＋依赖（`requirements.txt`）定死的；账号数据、备课台、密钥、配置、发音词典全是挂载卷——升级换镜像、数据不动。

## 3. 网关加站点块

```bash
ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53
cp /opt/tinkercode/deploy/Caddyfile /opt/tinkercode/deploy/Caddyfile.bak-$(date +%Y%m%d)-<原因>
vim /opt/tinkercode/deploy/Caddyfile     # 文末追加 deploy/caddy-listen-app.conf 里的块
docker exec deploy-caddy-1 caddy validate --config /etc/caddy/Caddyfile   # 必过才 reload
docker exec deploy-caddy-1 caddy reload  --config /etc/caddy/Caddyfile
```

块内容（也存了一份在仓库 `deploy/caddy-listen-app.conf`）：`listening.app.bayescode.com { encode zstd gzip; reverse_proxy listeningapp:8790 }`。证书自动签：**新域名首签要几十秒**，这期间 curl 连不上不是挂了，等等再试。DNS 不用动（泛解析已指这台）。

改完必须回写两件（规矩 2026-10-31 由《服务器部署指南》v1.2 立、现在在 07 §7.4；owner 定——改配置的应用会话**当场**做，不攒给 TinkerCode 会话事后收口；10-23~28 三次部署没这步，16 行网关配置一度成服务器孤本）：

1. **片段入本仓**：`deploy/caddy-listen-app.conf` 就是本应用网关块的仓库副本，块内容变了就改它、随本仓提交。
2. **完整版回填 TinkerCode 仓**：把服务器现行 `/opt/tinkercode/deploy/Caddyfile` 拉回来覆盖 `TinkerCode 仓 deploy/Caddyfile` 并提交，说明写清哪个应用、哪次部署、改了什么——**仓库版是重建服务器时的单源**。

## 4. 验证清单（从免费到花钱，按顺序）

| # | 验什么 | 怎么验 | 2026-10-28 结果 |
|---|---|---|---|
| 1 | 站开得起来、不被收录 | `curl -I https://listening.app.bayescode.com` → 303 到 /web/ 且有 `X-Robots-Tag: noindex` | ✅ |
| 2 | **访客不登录直接听** | 无痕窗口打开：侧边栏列出公共课（2026-10-28 是四集，现在 12 集）、点开能播、点词出讲解；界面没有上传按钮、底部有「登录」 | ✅（Playwright 无头：真播放 26.5s→29.5s、零 JS 报错） |
| 3 | **密钥和配置摸不到** | 匿名/登录 GET＋HEAD `/api-keys.txt`、`/server-config.json`、`/server-data/`、`/materials/`、`/pipeline/*` → 全 404（2026-10-28 堵的洞，serve.py GET/HEAD 白名单） | ✅ |
| 4 | 访客碰不到账号里的材料 | 匿名 POST `/api/upload` → 401；拿账号里的课名拼 URL 匿名打不开 | ✅（401 实测；课名指路是老检查，hosted 测试 29 项盖着） |
| 5 | 注册要邀请码、错码进不来 | 从侧边栏「登录」进注册页走一遍 | ✅（curl：错码「邀请码不对」、对码发 Secure+HttpOnly 会话） |
| 6 | 音频拖动 | `curl -H "Range: bytes=100-200" …/lessons/260821/audio.m4a` → 206 | ✅ |
| 7 | 登录态会话 | 注册/登录后 `/api/library` 的 `user` 是邮箱、自己的课和公共课都在 | ✅（探针账号 deploy-probe@bayescode.local） |
| 8 | **真材料备课六步（花钱，先跟 owner 说）** | 传一集 mp3＋讲稿，点「备课」，几分钟后变课、能播、点词能查 | 首次部署没跑（四集是开发机备好传的）；下次有新材料时在服务器上首跑 |
| 9 | 兄弟站无恙 | `curl -I https://sheep-and-word.app.bayescode.com` → 200；focus-miao 测试站 `https://focus-miao.test.bayescode.com` → 200（2026-11-06 接入） | ✅ |

兄弟站的名单会变：发版前先在服务器 `docker ps` 看一眼现有谁的容器，发完逐个探活，别只认表里写的两个。

真浏览器全流程回归（不花钱）：开发机 `<pywork python>` 现写一份打生产站的 Playwright 检查——脚本不入库，照这个形状写：进站→侧边栏列出公共课→Escape 收起→播《Coffee》→currentTime 前进→零 JS 报错（2026-11-03 加了预热那次走的是：预热卡图出→7 个词→横摊→精听卡→播放器 currentTime 前进）。

## 5. 日常运维

- **看日志**：`docker logs -f listeningapp`（json-file 自带 20m×3 轮转）。备课卡在哪：看 `server-data/<账号id>/materials/<材料id>/meta.json` 的 `state` 和 `failed_step`；备课台（诊断现场）在 `/opt/listening/materials/`、`/opt/listening/lessons/`，失败不拆。
- **重启**：`docker restart listeningapp`（会话落盘，在线用户不掉线）。
- **只换启动文件**（2026-12-09 立例：改了 `deploy/docker-compose.yml` 里跟代码无关的设置——内存上限、日志上限这类）：不重建镜像、不铺代码，程序还是线上现在那一版；启动文件换成体验版停的那一版里的那一份，镜像 tag 那一行保持线上现在的。先照常提交、钉到体验版并换过去（开发版里跑 `stable_copy.py invite`；体验版服务没开时，用**体验版目录里那份**脚本跑 `apply-update` 就换过去了——在开发版里跑它不管用；服务开着就请 owner 点「更新」），换之前确认没人在备课（`server-data/*/materials/*/meta.json` 里没有 `state` 为 `prepping` 的），再：
  ```bash
  TRIAL=$(git -C ../ListeningMaster-stable rev-parse HEAD)     # 体验版当前停的那一版（启动文件只认它的）
  LIVE=$(ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 "grep -o 'listening-app:[0-9a-f]*' /opt/listening/deploy/docker-compose.yml")
  git show $TRIAL:deploy/docker-compose.yml | sed "s/listening-app:TAG/$LIVE/" \
    | ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 "cat > /opt/listening/deploy/docker-compose.yml.new"
  ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 \
    "cd /opt/listening && mkdir -p /root/listening-config-backups \
     && diff deploy/docker-compose.yml deploy/docker-compose.yml.new; \
     docker compose -f deploy/docker-compose.yml.new config --quiet \
     && cp -p deploy/docker-compose.yml /root/listening-config-backups/docker-compose.yml.bak-\$(date +%Y%m%d)-<原因> \
     && mv deploy/docker-compose.yml.new deploy/docker-compose.yml \
     && docker compose -f deploy/docker-compose.yml up -d \
     && docker inspect -f 'mem={{.HostConfig.Memory}} log={{.HostConfig.LogConfig.Config}}' listeningapp"
  ```
  `diff` 只该多出这次加的那几行——有差异时它不返回 0，所以后面用 `;` 接下去、不是 `&&`；多出别的差异就停下，先照 07 §6.4 第 0 步弄清。备份放 `/opt/listening/` **之外**（放进去会被下次 `docker build` 打进镜像）。换容器会断几秒，换完照 §4 验一遍；以后的常规发版照旧走下面「更新代码」，铺过去的启动文件自然带着这一行。
- **更新代码**（2026-11-02 起，D55：线上没有「更新」，刷新就是新的；发的版本只认体验版）：
  ```bash
  # 发体验版当前停的那一版（owner 在它上面验过、说过「上」；不是开发版最新的提交）
  TRIAL=$(git -C ../ListeningMaster-stable rev-parse HEAD)
  ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 "rm -rf /opt/listening/pipeline /opt/listening/web"   # 先清上一版的两个代码目录（缘由见代码块下面）
  git -c core.autocrlf=false archive --format=tar $TRIAL | ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 "tar -x -C /opt/listening"
  git -c core.autocrlf=false archive --format=tar $TRIAL lessons | ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 "tar -x -C /opt/listening/server-data/shared"   # 公共课有新内容（预热、读音文件）时一起盖过去
  ssh -i ~/.ssh/tinkercode_deploy root@182.92.206.53 \
    "cd /opt/listening && docker build -f deploy/Dockerfile -t listening-app:${TRIAL:0:8} . \
     && sed -i \"s/listening-app:[0-9a-f]*\\|listening-app:TAG/listening-app:${TRIAL:0:8}/\" deploy/docker-compose.yml \
     && docker compose -f deploy/docker-compose.yml config --quiet \
     && docker compose -f deploy/docker-compose.yml up -d"
  ```
  **发以前看一眼有没有人在备课**（2026-12-10 起）：`grep -l '"state": "prepping"' /opt/listening/server-data/*/materials/*/meta.json`——有就等它备完再发。换了容器，备到一半的那一集就断了，服务重起来会把它改成「备课被中断了，点「重试」就好」，那位家长得重备一遍（再花一次钱）。
  **先清 `pipeline`、`web` 再盖**（2026-12-09 补进手册；2026-12-02 发 `ab6d148` 时当场就是这么做的）：`tar -x` 直接盖在旧目录上，上一版删掉或改过名的文件会留在原地，被 `docker build` 的 `COPY . .` 打进新镜像——那次切割引擎刚收进 `pipeline/slicing/`，为防旧 `pipeline/*.py` 残留，先清了这两个目录才盖。只清这两个代码目录：密钥、配置、`server-data/`、`materials/`、`lessons/` 都不在里面，动不着；旧容器跑的是镜像里自带的那份代码，清宿主机目录时站照常开着。
  sed 兼顾两种旧写法（2026-10-28 首次部署后 compose 里留的是字面 `:TAG`，不是短 sha——2026-11-03 就是被它绊了一脚）。**上线后别立刻连跑浏览器回归**：serve.py 有按 IP 的限流，两轮全链连打第二把会被拦（页面缺元素像出大事，其实等半分钟就恢复）。
  发版前提照 `docs/copies-and-release.md`：那一版在体验版上待过、两份测试（player、hosted_frontend）对它全过。镜像 tag 用那一版的提交短号——回滚时对着 tag 就知道退到哪一版。
  `api-keys.txt`、`server-config.json`、`server-data/`、`materials/`、`lessons/` 都不在镜像里，覆盖代码不影响它们。
  **带新代码的发版，镜像建好先别急着换容器**（2026-12-10 立例）：上面那条拆成两段——先只跑到 `docker build`，拿新镜像起一个一次性容器，在服务器自己的 Linux 上把新代码真跑一遍，过了再接着换启动文件、起容器：
  ```bash
  docker run --rm -i --network none --entrypoint python listening-app:<短sha> - < 彩排脚本.py
  ```
  不连网、不挂任何真数据、跑完即焚。脚本照 `tests/` 里相应检查的形状写（临时目录里造假数据、调 `pipeline/serve.py` 里的函数、打印结果），不入库。它替不了 owner 在体验版上的亲验，只是上线前多一道机器验证。
- **备份**：`server-data/` 是各家上传的资料库＋公共课库，丢了无法重建。定期打包拉回开发机：`ssh … 'cd /opt/listening && tar -czf - server-data' > server-data-$(date +%F).tar.gz`。
- **找回密码**：没有自助（SPEC-009 不做），家长找 owner、owner 转给 claude：照 `pipeline/accounts.py` 的 `register` 写法生成 PBKDF2 哈希，在服务器 `server-data/accounts.json` 里重写该邮箱那条，顺手清它的旧会话。
- **换邀请码**：改 `/opt/listening/server-config.json` 的 `invite` 后 `docker restart listeningapp`。新码只告诉 owner，不写进仓库。换前把旧配置备份到构建目录**之外**（`/root/listening-config-backups/`）——放在 `/opt/listening/` 下会被下次 `docker build` 打进镜像。验新码不用建账号：拿一位数密码去注册，新码报「密码至少 6 位」、旧码报「邀请码不对」（先验邀请码、后验密码长度）。

## 6. 回滚

| 出问题的层 | 回滚动作 |
|---|---|
| 应用（代码） | `sed` 把 compose 里的 tag 换回旧镜像 tag → `docker compose -f deploy/docker-compose.yml up -d`（旧镜像别删就有得回；数据卷不动） |
| 启动文件（内存上限这类，没换镜像） | 把备份换回去再起：`cp /root/listening-config-backups/docker-compose.yml.bak-<…> /opt/listening/deploy/docker-compose.yml && cd /opt/listening && docker compose -f deploy/docker-compose.yml up -d` |
| 网关配置 | `cp /opt/tinkercode/deploy/Caddyfile.bak-<…> /opt/tinkercode/deploy/Caddyfile && docker exec deploy-caddy-1 caddy validate --config /etc/caddy/Caddyfile && … caddy reload …` |
| 下线整站 | 网关 Caddyfile 里删掉 listening 那个站点块 reload（域名打不开：HTTPS 握手失败、浏览器报连接错误，不是 404——2026-12-09 拿没有站点块的子域名实测）；不删块、只 `docker stop listeningapp` 也行 |

## 7. 发版记录

| 时间 | 操作人 | Commit | 镜像 tag / 回滚点 | 结论 |
|---|---|---|---|---|
| 2026-12-10 | claude（owner 回「做，并且上线」——授权不等他在体验版上亲验，第三次；代替的机器验证：换版本那份 28 项、网站 33 项、播放器 108 项、网站服务 29 项、上传 22 项、备课 11 项、账号 14 项、文档 36 项全过，新加的四条检查都做过咬人自检；新镜像先在服务器上拿一次性容器（不连网、不挂真数据）彩排过） | `cf57f04`（＝体验版当前那版，体验版目录里经 `apply-update` 换到；仅代码升级，12 集公共课 `lessons/` 自 `e308991` 未变动、沿用挂载卷；先清 `pipeline`、`web` 再盖入，11 个关键文件逐个比过指纹） | `listening-app:cf57f04a`（旧镜像 `listening-app:2bedef1b` 保留回滚；启动文件备份 `/root/listening-config-backups/docker-compose.yml.bak-20261210-before-cf57f04a`，换完核对过除镜像那一行逐字没变） | 两件上线：① 服务起来先清账（SPEC-009 R7，D65）——备到一半停了的材料，下一份服务起来时改成「备课被中断了，点「重试」就好」、备课台拆掉，重试和删除不再被挡；② 回话以前先读完请求体（SPEC-008 R13）——拒绝的话不再被冲掉。连同同日下午的「备课时点更新被拒绝」（D64）、12-09 的耳机图标一起上线。换前确认没有备课在进行（账号里的材料 0 份）、换容器 10 秒（14:24:32–14:24:42）。彩排结果：卡住的材料被清、备课台拆了、重试被受理，分两段发的请求被拒时回话 3 次全到。线上实测：容器 `/api/version` 报 hosted、`docker inspect` 内存上限 1073741824、日志 `20m`×3；网关容器内探活应答；HEAD 200＋noindex、GET / 303、`/api/library` 12 集公共课、`/api-keys.txt`／`/server-config.json`／`/pipeline/serve.py`／`/server-data/` 全 404、`260821` 音频 Range 206、页面脚本是新的；会话记录换前换后都是 2 条；容器日志零报错、内存 19MB；无头浏览器当访客开《Coffee》→侧边栏 12 节→收起→播放位置前进→零 JS 报错（7 项全过）；兄弟站应答码同换前基线 |
| 2026-12-09 | claude（owner 回「上」） | `ad17ee1`（**只换启动文件、代码和镜像不动，仍 `2bedef1b`**；体验版经 `invite`＋`apply-update` 换至 `ad17ee1`，线上取它那份 compose、镜像 tag 那一行保持线上的） | 不换镜像；回滚点 `/root/listening-config-backups/docker-compose.yml.bak-20261209-mem-limit`（放在构建目录之外） | 容器补内存上限 `mem_limit: 1g`（07 §三第 3 条；实测备课最重约 350MB）。换容器 10 秒（18:03:12–18:03:22），换前确认没有备课在进行。线上实测：`docker inspect` 内存上限 1073741824、日志仍 `20m`×`3`、项目名仍 `listening`；网关容器内探活 1 秒内应答、`copy` 为 hosted；303＋noindex、`/api/library` 12 集公共课、`/api-keys.txt`／`/server-config.json`／`/pipeline/serve.py` 全 404、`260821` 音频 Range 206；会话记录换前换后都是 2 条（登录状态没掉）；容器日志零报错；兄弟站探活同换前基线 |
| 2026-12-02 | claude（owner 下令「体验版、正式版同步上线」） | `2bedef1`（仅代码升级，12 集公共课 `lessons/` 自 `e308991` 未变动、沿用挂载卷；体验版 `ListeningMaster-stable` 经 `stable_copy.py` 同步换至 `2bedef1`） | `listening-app:2bedef1b`（旧镜像 `listening-app:e308991a` 保留回滚） | 百炼 2027-03-01 下线语音模型迁移上线：机器耳朵 `pipeline/slicing/ear.py` 迁到 `qwen-audio-3.1-asr-flash`（直连 HTTP＋Base64＋静音折空串），口语实验页实时转写迁到 `qwen-audio-3.1-asr-flash-streaming`。交版前播放器 103 项、网站 29 项、切片 24 项、文档 36 项全过。线上实测：容器 `/api/version` 报 hosted、容器内 `ear.MODEL` 为 `qwen-audio-3.1-asr-flash`、日志零报错、`X-Robots-Tag: noindex` ✓、`/api-keys.txt`／`/server-config.json`／`/pipeline/slicing/ear.py` 全 404、`/api/library` 12 集公共课完整、`260821` 音频 Range 206、兄弟站 200 无恙 |
| 2026-12-02 | claude（owner 确认方案并下令「钉到体验版并正式上线」） | `e308991`（代码＋12 集公共课 `lessons/` 一并同步；体验版 `ListeningMaster-stable` 同步换至 `e308991`） | `listening-app:e308991a`（旧镜像 `listening-app:ab6d1489` 保留，数据回滚＝盖回 `ab6d148` 的 `lessons/`） | 嘉宾说话人修复与 5 角色配色上线：引擎 1.1.1（PDF 整行加粗独立行＋`Clip from`＋`.txt` 冒号单次嘉宾，修 BBC 6 Minute English 9/10 集嘉宾录音标成主持人；`align.py` 换人句首保护）；前端角色色扩至 5 套（`a–e`）；9 集受影响课（及 `260821`/`261009` 引擎号）回刷并同步到 `server-data/shared/lessons/`。线上实测：容器 `/api/version` 报 hosted、`X-Robots-Tag: noindex` ✓、`/api-keys.txt` 404、`style.css`/`app.js` 含 `--spk-e`/`SPK_SLOTS`、`/api/library` 12 集公共课完整、`251009`/`250807`/`250123`/`250918`/`250130` 嘉宾角色全部到位、`250814` 新拷 `grownups.mp3` Range 206、兄弟站 200 无恙 |
| 2026-12-02 | claude（owner 在体验版点「更新」验过 `ab6d148` 后说「上」） | `ab6d148`（＝体验版当前那版；清 `/opt/listening/pipeline`、`web` 后盖入，避免旧 `pipeline/*.py` 残留；12 集 `lessons/` 自 `9ce28ac` 未变动、沿用挂载卷） | `listening-app:ab6d1489`（旧镜像 `listening-app:4e217d6` 还在，可回滚） | 整站镜像升级：预热按钮小声波穿框修复（独立 `@keyframes eq-sm` 4→14px 居中伸缩），连同 `4e217d6` 之后的切割引擎打包（SPEC-012）、无讲稿备课（SPEC-013＋`wordfreq` 依赖）与 `align.py` 三处小修一并上线。线上实测：容器 `/api/version` 报 hosted、`/web/style.css` 含 `eq-sm`、匿名 `/api/library` 12 集全列、`X-Robots-Tag: noindex` ✓、`/api-keys.txt` 404、`251009` 预热读音与 `260821` 主音频 Range 206、兄弟站 200 无恙 |
| 2026-11-22 | claude（owner 说「上服务器吧」——继 11-03 后第二次授权跳过体验版亲验，代替的机器验证：8 集验声音放出来的时间几乎全部差不到 50 毫秒＋金样 19＋播放器 103＋网站 29＋文档 36） | `9ce28ac` 的 `lessons/`（**只盖数据，代码和镜像不动、仍 `4e217d6`，无需重启**——lessons 从挂载卷现读） | 数据卷 `server-data/shared/lessons/`（回滚＝盖回 `4e217d6` 的 lessons） | 公共课 4→12 集：新 8 集 BBC6min（250130 音乐人/250605 礼貌/250626 植物肉/250731 manosphere/250807 flourishing/250814 大人买玩具/250821 零食/251009 好公民，含预热和读音）；顺带 250918/250123 按讲稿并回连字符词（4 句，随金样重锁）。线上 curl：250130 lesson.json 200、250605 音频 Range 206、251009 预热读音 206、260821 无恙、匿名资料库 12 集全列、noindex ✓。体验版的钉（9ce28ac）留着没撤，owner 随时可点着对 |
| 2026-11-03 | claude（owner 说「确实有问题，你就现在上吧」——他明确说验不了逐句听，授权机器验证代发；**这是第一次跳过他在体验版亲验的上线**，代替的是：金样考卷 14 项、test_docs 33、test_player 三课 103/98/98、逐课 lesson.json diff 检查） | `a4ae23a` 的 `lessons/`（**只盖数据，代码和镜像不动、仍 `4e217d6`，无需重启**——lessons 从挂载卷现读） | 数据卷 `server-data/shared/lessons/`（回滚＝盖回 `cf01950` 的 lessons） | 公共课数据刷新：250123 的 38 处旧句首按其自家耳朵报告值修正；250918 句 15 you'll 拼回＋句 18 句尾；260821 句 82 Itmeans→「–– it means」（引擎 1.0.1 缩略词拼回，SPEC-003 R10）。中文/生词/分段/预热全沿用（仅两句新中文）。线上 curl 验证：250123 句 2 起点 11.78 ✓、250918 you'll ✓、260821 it means ✓、261009 无恙 ✓ |
| 2026-11-03 | claude（owner 说「服务器也同步更新吧，记得把几个材料都加上预热模块」） | `4e217d6`（=体验版当前那版） | `listening-app:4e217d6`（旧镜像 `934f5488` 还在，可回滚） | 三件上线：预热环节（D56/D57 横摊＋先英后中＋句中点词）、环节进入页两张节目卡（D58）、四集公共课补齐预热数据和读音文件（lessons 盖到 server-data/shared）。浏览器全链过：预热卡图出→预热 7 词→横摊→精听卡→播放器播起来→零 JS 报错；303/noindex、warmup mp3 Range 206、art 200、兄弟站无恙 |
| 2026-11-02 | claude（owner 说「换个新的就完了」） | 不变（`934f5488`） | 镜像不变；旧配置备份 `/root/listening-config-backups/server-config.json.bak-20261102` | 只换邀请码（旧码进过公开仓库）：重启后旧码拒、新码过；线上只有部署探针一个账号，无陌生注册 |
| 2026-10-28 | claude（owner 下指令部署） | `934f5488` | `listening-app:934f5488`；网关备份 `Caddyfile.bak-20261028-add-listening` | 首次部署。验证清单 1-7、9 全过（第 8 项真材料备课留到下次）；同批堵了密钥泄露洞（对外模式 GET/HEAD 白名单），hosted 29 项全绿 |
| 2026-09-28 | claude | （旧机 39.105.73.114 的部署，随换机作废） | 旧机 systemd 形态；机器已被 182.92.206.53 取代 | 旧机服务还在跑旧代码（含已堵的洞，域名从未公开）；**等 owner 发话再下线** |

## 8. 旧机器（39.105.73.114）处置

统一部署机定了 182.92.206.53 后旧机作废：上面还有 2026-09-28 部署的 systemd 版 `listening` 服务和 `/opt/listening`、`/opt/WordsAudio`。旧域名 `listen-app.bayescode.com` 的 DNS 已删。

**2026-11-02 服务已停**（`systemctl disable --now listening`）：DNS 删了，但按 IP 强连（`curl --resolve listen-app.bayescode.com:443:39.105.73.114 …`）匿名取 `/api-keys.txt` 仍是 200——老代码没有 GET 白名单。停后三条路径都 502，同机的 bayescourse.gewucode.cn 无恙。要临时拉回来：`systemctl enable --now listening`（别拉，它带着洞）。**剩下的清目录（`/opt/listening` 里还有一份旧密钥文件、`/opt/WordsAudio`）和删网关里 listen-app 那块，等 owner 发话再做**——那台还跑着别人的站，动网关要先备份、改完先 validate 再 reload（做法同 07 §7.2）。
