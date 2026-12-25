# 切割质量报告 · 250605

引擎 slicing/1.2.0（SPEC-012）。低于线先查讲稿和录音是不是同一版，再查机器耳朵有没有被限流。

- **对上率**：994/1044（95%）——红线 80%
- **首末词通过率**（机器耳朵）：正文 84 句，第一个词听到的 78/84（93%）、最后一个词听到的 80/84（95%）
- **边界挪动**：句首中位 -60 毫秒（最远 150 毫秒）、句末中位 -60 毫秒（最远 110 毫秒）。机器耳朵另挪 58 处（试探距离上限 600 毫秒）
- **疑点句**（要人耳抽查）：机器挪到头也没听到的 4 处、照人耳确认改的 0 处、照人定说话人改的 0 处
- 机器耳朵缓存：新听 29 段、现成 164 段
  - 第 32 句结尾「Well, we'll find out the correct answer …」，机器听到「well we'll find out the correct answer l」
  - 第 40 句结尾「It's very, very informal… and he can't r…」，机器听到「very very informal and he can't remember」
  - 第 65 句结尾「If you make excuses for someone, you try…」，机器听到「if you make excuses for someone you try 」
  - 第 77 句开头「Innit is a short form of the tag questio…」，机器听到「in it is a short form of the tag questio」

（这页是汇总；细账在 align_report.md、bounds_report.md、ear_report.md。）
