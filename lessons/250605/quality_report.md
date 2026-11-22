# 切割质量报告 · 250605

引擎 slicing/1.1.0（SPEC-012）。低于线先查讲稿和录音是不是同一版，再查机器耳朵有没有被限流。

- **对上率**：988/1141（87%）——红线 80%
- **首末词通过率**（机器耳朵）：正文 84 句，第一个词听到的 77/84（92%）、最后一个词听到的 80/84（95%）
- **边界挪动**：精修句首中位 -60 毫秒（最远 150）、句末中位 -60 毫秒（最远 110）——超过 200 毫秒查精修搜索范围；机器耳朵另挪 58 处（上限 600 毫秒）
- **疑点句**（要人耳抽查）：机器挪到头也没听到的 3 处、照人耳确认改的 0 处、照人定说话人改的 0 处
- 机器耳朵缓存：新听 0 段、现成 164 段
  - 第 16 句结尾「Recently, this is how it went a boy was …」，机器听到「this is how it went a boy was walking pa」
  - 第 33 句结尾「Well, we'll find out the correct answer …」，机器听到「well we'll find out the correct answer l」
  - 第 65 句结尾「If you make excuses for someone, you try…」，机器听到「if you make excuses for someone you try 」

（这页是汇总；细账在 align_report.md、bounds_report.md、ear_report.md。）
