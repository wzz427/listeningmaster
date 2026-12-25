# 切割质量报告 · 250807

引擎 slicing/1.2.0（SPEC-012）。低于线先查讲稿和录音是不是同一版，再查机器耳朵有没有被限流。

- **对上率**：919/967（95%）——红线 80%
- **首末词通过率**（机器耳朵）：正文 77 句，第一个词听到的 65/77（84%）、最后一个词听到的 72/77（94%）
- **边界挪动**：句首中位 -40 毫秒（最远 170 毫秒）、句末中位 -70 毫秒（最远 130 毫秒）。机器耳朵另挪 51 处（试探距离上限 600 毫秒）
- **疑点句**（要人耳抽查）：机器挪到头也没听到的 6 处、照人耳确认改的 0 处、照人定说话人改的 0 处
- 机器耳朵缓存：新听 6 段、现成 200 段
  - 第 29 句开头「Oh,」，机器听到「ooh」
  - 第 29 句结尾「Oh,」，机器听到「ooh」
  - 第 33 句开头「Phil.」，机器听到「fell」
  - 第 33 句结尾「Phil.」，机器听到「fell」
  - 第 34 句结尾「Well, we'll find out the correct answer …」，机器听到「we'll find out the correct answer later 」
  - 第 46 句结尾「For example, in Japan, women flourished …」，机器听到「for example in japan women flourished mo」

（这页是汇总；细账在 align_report.md、bounds_report.md、ear_report.md。）
