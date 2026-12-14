# 自建 TVBox 接口（最小可维护版）

一份放在公网上的 `config.json`，TVBox 里只填这一个地址。仓库每天自动巡检，
把失效的站点剔除，你不需要再到处找别人的接口。

## 文件说明

| 文件 | 作用 |
| --- | --- |
| `config.json` | 接口本体。TVBox 读的就是它 |
| `check.py` | 巡检脚本，只用 Python 标准库，无依赖 |
| `.github/workflows/check.yml` | 每天北京时间 18:00 自动跑一次巡检并提交 |

## 接口地址怎么填

TVBox 里填的必须是**能直接返回 JSON 原文**的地址，不能是 GitHub 网页地址：

```
# 直连（境外/有代理时）
https://raw.githubusercontent.com/你的用户名/仓库名/main/config.json

# 国内推荐（CDN 加速）
https://cdn.jsdelivr.net/gh/你的用户名/仓库名@main/config.json
```

判断标准：用电视/手机浏览器打开这个地址，看到的是 `{ "sites": [...] }` 这样的
JSON 文本就算成功；如果打开的是 GitHub 页面，或者提示 404，TVBox 一定加载不出来。

## 在电视上配置

1. 打开 TVBox，进入右上角「设置」→「配置地址」。
2. 填入上面的地址，点确定。
3. 返回首页，等它加载完；如果首页空白，说明接口地址没拿到内容，回去检查第 1 步。
4. 电视上装不了输入法时，用「扫码」方式把地址推过去。

## 怎么加点播站点

在 `config.json` 的 `sites` 数组里追加一项，最少需要这几个字段：

```json
{
  "key": "mysite",
  "name": "显示的名字",
  "type": 1,
  "api": "https://站点域名/api.php/provide/vod/",
  "searchable": 1,
  "quickSearch": 1,
  "filterable": 1
}
```

加之前先用浏览器打开 `api` 地址后面拼上 `?ac=videolist&pg=1`，
能看到一堆片名数据才值得加，否则加了也是空的。

- `type` 1：苹果 CMS 类点播接口（最常用）
- `type` 0：直链或直播源列表
- `type` 3：爬虫（需要配套 jar，最复杂，也最容易被塞私货，不建议一上来就碰）

## 直播部分

`lives` 里每一项就是一组直播源，`url` 指向一个 m3u 或 txt 播放列表，
`epg` 是节目单地址。公开的 IPTV 列表可以直接引用，失效了删掉换一个即可。

## 本地手动巡检

不想依赖 GitHub Actions 时，在自己电脑上跑：

```bash
python check.py --dry-run   # 只看结果，不改文件
python check.py             # 检测并就地更新 config.json
```

输出会列出每个站点/直播源的状态，`[DEL]` 表示检测不通过。

## 注意事项

- 这份配置本身不含任何片源，只是清单；片源质量取决于你填进去的站点。
- 接口 JSON 可以下发可执行的爬虫规则，来源不明的接口等于把设备网络权限交出去，
  别在装了 TVBox 的电视上登录支付、网银类账号。
- 公开站点多为未授权聚合，随时可能关站，这也是它无法长期稳定的根本原因；
  自己长期要看的内容，建议用自有片源（Jellyfin/Emby 之类）来承载。
