# 配置、复核与交付

使用pack.example.json新建专辑。type为static或dynamic，默认static。background默认transparent，只有明确指定才white。reward_enabled默认false，独立于引导语。ip_name与ip_version绑定正式IP；character为专辑内相对路径，从正式库复制，构建记录其SHA256。guidelines_version记录实际读取规范的日期。名称、介绍、署名不能空。

静态输入static_raw/01.png等高清图，构建等比缩到240平方。动态逐张设置 `"source": "gif"` 时，输入 `gif_raw/01.gif` 等已渲染文件，构建原样复制、登记哈希并检查，不重编码、不改帧时长；`prompts` / `gen` 不为该项生成分镜。旧配置缺省 `source` 为 `sheet`，继续读取 `sheets/01.png` 等4×4连续分镜；`keep_frames` 仅用于该路线。两种动态来源可混用，每张须是一段真实动作。必需assets_raw/cover.png、icon.png、banner.png；开启赞赏再加reward_guide.png、reward_thanks.png。

plan写素材清单，prompts按类型输出，build构建草稿并check，check保存报告。失败退出非零。旧文件保留但警告，不纳入交付包；旧ZIP不表示当前修改已交付，以交付状态和哈希为准。

同一专辑的分批试稿集中在同一个系列工程下，使用统一场景编号和总预览入口，区分已认可、待确认、待修正与未制作。每张的原图、实际生图记录和检查记录随场景保留，不因逐次试做而在IP工程根目录不断创建独立专辑。整理已有文件时核对移动前后哈希，保留历史调用中的原始路径并另记新旧映射；修复可运行脚本的路径，不能把历史记录改写为新调用。

透明检查核查非空主体、有效透明区域及边缘，异常面积提示目视，不能证明没有白边或画入的棋盘。首次艺术家资料按缺项提供头像640平方≤500KB、主页横幅750×400≤80KB；IP形象头像240平方在使用该平台功能时按需提供，可复用合适封面，与艺术家头像分开。

## 目视记录

查看预览.html中全部成品，切深浅背景，动态实际播放。复制检查报告.json内完整files映射，保存目视复核.json：

```json
{
  "status": "passed",
  "reviewer": "实际检查者",
  "files": {},
  "checks": {"identity":"passed","edges":"passed","content":"passed","assets":"passed","animation_or_static":"passed"},
  "resolved_warnings": [],
  "notes": "实际观察、警告处理结论；用户确认与平台查重另列"
}
```

files必须替换为当前报告映射，不是空对象；resolved_warnings对应全部当前warnings，notes说明复核结论。记录实际查看，不得自动代用户确认。release拒绝过期哈希，并只装当前清单。之后修改原图再构建复核，不能直接修submit后沿用旧报告。

scripts/test_pipeline.py使用临时合成图验收白底、缺图、过期状态、旧文件混包、赞赏开关和真实动态，既不调用付费API也不投稿。
