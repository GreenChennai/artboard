import React, { useEffect, useRef } from 'react';
import { X } from 'lucide-react';

interface Props {
  onClose: () => void;
}

const SECTIONS: Array<{ title: string; rows: Array<[string, string]> }> = [
  {
    title: '工具切换',
    rows: [
      ['搜索命令与项目', 'Ctrl + K'],
      ['选择 / 移动工具', 'V'],
      ['测量间距', 'Alt + 悬停'],
      ['图层独显 / 恢复', 'Alt + 单击眼睛'],
      ['重命名图层', '双击图层名'],
      ['文字编辑工具', 'T'],
      ['抓手平移工具', 'H'],
      ['缩放工具（Alt+单击缩小）', 'Z'],
      ['临时抓手（任何工具下按住拖动）', 'Space'],
    ],
  },
  {
    title: '编辑与保存',
    rows: [
      ['撤销未保存编辑', 'Ctrl + Z'],
      ['重做（两种均可）', 'Ctrl + Shift + Z / Ctrl + Y'],
      ['保存修改', 'Ctrl + S'],
      ['取消选区 / 关闭弹窗 / 退出工具', 'Esc'],
      ['原位编辑文本节点', '双击文字 / T'],
    ],
  },
  {
    title: '画布缩放',
    rows: [
      ['适屏显示', 'Ctrl + 0'],
      ['100% 实际像素', 'Ctrl + 1'],
      ['放大 / 缩小', 'Ctrl + = / Ctrl + -'],
      ['以光标为中心缩放', 'Ctrl + 滚轮'],
    ],
  },
  {
    title: '图层顺序（同层叠上下文）',
    rows: [
      ['上移一层', 'Ctrl + ]'],
      ['下移一层', 'Ctrl + ['],
      ['置顶', 'Ctrl + Shift + ]'],
      ['置底', 'Ctrl + Shift + ['],
      ['快速上下移（兼容旧习惯）', 'Alt + ↑ / ↓'],
    ],
  },
  {
    title: '视图与微调',
    rows: [
      ['隐藏 / 显示停靠面板（净屏预览）', 'Tab'],
      ['微调 1px', '方向键'],
      ['微调 10px', 'Shift + 方向键'],
      ['临时关闭磁吸参考线', 'Alt（拖动时按住）'],
      ['同父空间多选', 'Shift + 点击'],
    ],
  },
];

export const ShortcutsModal: React.FC<Props> = ({ onClose }) => {
  const dialogRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    dialogRef.current?.focus();
    return () => { opener?.focus?.(); };
  }, []);
  return (
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <div
        ref={dialogRef}
        className="modal-card shortcuts-modal"
        role="dialog"
        aria-modal="true"
        aria-label="快捷键指南"
        tabIndex={-1}
        data-testid="shortcuts-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-head">
          <div>
            <h2 className="modal-title">快捷键指南</h2>
            <p className="modal-sub">Photoshop / Illustrator 习惯：输入框与文本编辑态会自动让渡，不抢占按键。</p>
          </div>
          <button type="button" className="btn btn-ghost btn-icon" onClick={onClose} aria-label="关闭快捷键指南">
            <X size={17} />
          </button>
        </div>
        <div className="shortcuts-grid">
          {SECTIONS.map((sec) => (
            <section key={sec.title} className="shortcut-section">
              <h3>{sec.title}</h3>
              {sec.rows.map(([label, keys]) => (
                <div key={label} className="shortcut-row">
                  <span>{label}</span>
                  <kbd>{keys}</kbd>
                </div>
              ))}
            </section>
          ))}
        </div>
      </div>
    </div>
  );
};
