### 0.3-todo
- 删掉nes.css 因为ai最后没怎么用
- 生成出来的json文件加入git ignore, 整理文件架构

### 0.2-bug修复
- latex渲染修复
- 作者改为按照blog独立
- sentencetransformer嵌入生成(Deepseek说：修了一个坑，这个 env 里 numpy 必须先于 torch 导入会让 XPU 报 0 个设备，所以 backend 先 import torch，worker 路径也保证了顺序。)
- 嵌入现在是 build 自动做的：python build.py 不需要再手动跑 embed
- 为了避免重复生成, 预存summary(hash)-embedding pair
- 配置文件全放到./content
- 更新了相应的README

### 0.1-AI写的第一个版本

### init-Prompt?