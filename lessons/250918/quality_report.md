# 切割质量报告 · 250918

引擎 slicing/1.2.0（SPEC-012）。低于线先查讲稿和录音是不是同一版，再查机器耳朵有没有被限流。

- **对上率**：894/937（95%）——红线 80%
- **首末词通过率**（机器耳朵）：正文 61 句，第一个词听到的 56/61（92%）、最后一个词听到的 54/61（89%）
- **边界挪动**：句首中位 -80 毫秒（最远 160 毫秒）、句末中位 -60 毫秒（最远 110 毫秒）。机器耳朵另挪 44 处（试探距离上限 600 毫秒）
- **疑点句**（要人耳抽查）：机器挪到头也没听到的 2 处、照人耳确认改的 0 处、照人定说话人改的 0 处
- 机器耳朵缓存：新听 45 段、现成 192 段
  - 第 23 句结尾「Well, we'll find out the answer later in…」，机器听到「well we'll find out the answer later in 」
  - 第 62 句结尾「If you've enjoyed this episode, then hea…」，机器听到「if you've enjoyed this episode then head」

（这页是汇总；细账在 align_report.md、bounds_report.md、ear_report.md。）
