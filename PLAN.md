- nes.css主题
- 生成静态网页 方便后续托管到github
- 但不要依赖actions(太慢了 每次都得下依赖), 最好本地生成，只上传

首页: ./index.html
Name, 介绍（markdown->html?），联系方式
然后是最近的几个blog
然后是publications
然后是footer

Header: About/Blog/CV/search/dark&light theme

CV: 参考 al-folio, 按照配置文件生成网页, 不过也要生成可配置格式的pdf
网页上只需要一堆块，块之间有点间隔 + 块里面是标题和内容就行
只需要 Contact Info, Summary, Experience, Education, Publication, Skils


Blog: ./blog.html
- 可以生成blog
- blog可以传统查询 (在blog的第一页 然后边打字边搜索结果预览 正在输入即鼠标指针在哪个输入框焦点的时候显示 如果鼠标点击别处不显示结果 然后结果是超链接可以跳转到对应blog文章)

Blog细节: ./blog/{blog_id}.html
- blog有排布标准文件，根据标准文件抓取元素生成
- blog写的格式是markdown 转html?
- 文章顶部 特殊标记标记作者，发布日期, 文章tag, (不显示)总结、语言
- 文章中间部分是markdown写的文章本体
- 有变量控制每页最多显示多少条blog 分页
- blog的第一页顶部应该是一个可配置标题, 然后底下是PCA分出来的文章嵌入2D点云 根据每个文章的总结的嵌入(本地用qwen3embedding, 然后本地py脚本获得2D PCA位置，然后在网页上的效果是鼠标移动到那一片就像一个放大镜一样 外推周边的点 放大中间的点 然后显示那个文章的标题 点云背景是黑色/白色 取决于网页主题 每个点颜色随机) (如果没总结或者总结被注释掉的文章代表不想放到pin到第一页的这个里，就不需要这一套 博客也分语言，根据网页选择的显示语言决定要用哪个)

返回顶部按钮

Footer:
- 每个页面的底部有一个footer, 有html/格式文件自定义啥样