# Visual implementation brief

Reference: junk-cleaner-concept.png, imagegen built-in, 1536 × 1024.
The supplied written spec and autonomous execution directive are authoritative.

- Dark navy canvas #10151f; frosted sidebar #151c29; mint #71e5b6; gray border #344254; white #f3f6fc; muted #a5b0c1; amber warnings.
- Desktop: 230px sidebar, 32px main gutters. Unified category list, expandable file rows, horizontal summary and mint primary button. No marketing material or static image UI.
- System font stack with Chinese PingFang SC. Heading 30px/650, primary amount 48px/700, controls 14px/500, rows 16px, metadata 12px.
- Lucide outline icons, 20px navigation, 22px category icons, consistent 1.75px stroke. Rounded 14px panels, 10px controls, focus rings, reduced-motion support.
- Required text: MacButler, 系统概览, 垃圾清理, 应用卸载, 残留猎手, 软件管家, 本地处理 · 废纸篓可恢复, 扫描缓存与日志，清理前逐项预览, 重新扫描, 可清理空间, 预览清理, 运行中应用的缓存已自动跳过.
- Other views use the same shared list/summary components. App detail uses a right drawer; cleanup uses a centered preview dialog with explicit confirmation and rejected-path reasons.
- Mobile: horizontal scrollable navigation, stacked summary and full-width dialog. No page overflow.
- Intentional reference deviations: remove fake window traffic-light controls; show real API data (no fixed 2.46 GB); use Chinese names for all five categories; full disk permission banner appears only when the API reports missing access.
