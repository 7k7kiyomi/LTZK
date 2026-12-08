# QGIS 数据源管理

桌面系统使用 QGIS 3.28.15 的 QgsDataSourceManagerDialog 统一管理矢量、栅格、数据库及网络数据源。

## 使用方式

在地图工作区选择“数据源管理器”或使用 Ctrl+L。矢量、栅格和 WMS/WFS/WCS 入口定位到相应页面。

- GeoPDF 整页地图通过栅格页面添加；多页文件需选择页面。
- GeoPDF 矢量要素通过矢量页面添加，并选择驱动识别出的子图层。
- GPKG 等多图层来源支持多选和分组加载。
- 拖入 PDF 时列出可读取的栅格与矢量候选；缺少地理参考时返回定位错误。
- 添加图层后转换范围到画布坐标系，设置活动图层并定位。
- 替换矢量来源保留图层 ID、树位置和工程引用；存在未保存编辑时拒绝替换。

数据提供者、编码与打开选项由已安装的 QGIS/GDAL 驱动决定。数据库与网络服务需要相应连接权限。

## 实现入口

| 文件 | 职责 |
|---|---|
| WorkspaceDataSourceLoader.h/.cpp | 提供者查询、子图层选择、图层创建及地理参考检查 |
| WorkspaceDataSources.cpp | 管理器生命周期、信号连接、图层注册与定位 |
| WorkspaceLayerTools.cpp | 工作空间图层工具 |
| LTZK.cpp/.h/.ui | 菜单、工具栏与拖放入口 |

## 构建与测试

安装 Visual Studio C++ 工具链、Qt 5 和 QGIS 3.28.15 开发依赖，配置工程头文件与库路径后构建 LTZK.vcxproj 的 Release/x64。

运行时测试入口：

```powershell
cmd /c tests\run_workspace_data_sources_runtime_test.cmd
cmd /c tests\run_workspace_data_source_host_test.cmd <build-object-directory>
```

测试涉及 GPKG、GeoTIFF、GeoPDF、非文件 URI、跨坐标系范围转换和无效输入处理。
