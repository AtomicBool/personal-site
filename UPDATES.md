### 1.2
- 修复pdf标题没本地化解码

### 1.1
- CV 更多本地化支持

### 1.0
- ./tmp下操作embedding cache/git上传/pdf生成
- 修复了edge浏览器提前退出后pdf生成不了的问题
- cache按照.npz而不是json存储

### 0.91/0.92
- 修复了AI写的bug
- build.py 和 publish.py 增加 `-c/--content DIR`，可选择从什么文件夹当作 content/ 生成和发布（publish.yml 也从该目录读取）

### 0.9
- publish.yml现在也在./content/了

### 0.8
- blog可以带具体时间不止日期
- vscode workspace

### 0.7 
- 使用模式

### 0.6.1
- bug修复, contacts没被正常渲染

### 0.6
- 发布脚本 ./publish.py

### 0.5
- 处理PCA点重叠情况

### 0.4.1
- 修改summary方便看效果

### 0.4
- 清理git历史大文件
- 删掉了数学latex支持用的一个大文件

### 0.3
- 删掉nes.css 因为ai最后没怎么用
- 修复了静态网页的搜索问题
- 整理文件架构，确保静态网页独立运行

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