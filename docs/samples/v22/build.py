"""离线生成九版城市编辑样稿，目标必须为空。"""
from pathlib import Path
import shutil
import sys
from PIL import Image
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts'))
from compose import compose


def build(dst):
    sheet=Image.new('RGB',(1056,1032),'#d5dadf')
    for row,layout in enumerate(('type','split','cover')):
        for col,(w,h) in enumerate(((1080,1440),(1080,1080),(1920,1080))):
            folder=dst/f'{layout}-{w}x{h}'
            brief=dict(title='沿江行走',subtitle='A walk along the river',kicker='城市观察   /   FIELD NOTES',
                       body='穿过桥下的阴影，\n在楼群之间重新遇见江面。',source='珠江新城    /    广州',layout=layout,
                       width=w,height=h,focus=[.73,.46],style='swiss-editorial',
                       image=str(ROOT/'assets/map/samples'/('iso-cbd-darktech.png' if layout=='cover' else 'iso-cbd-paper.png')))
            info=compose(brief,folder)
            # 分发样稿只从宿主选择技能，不携带构建机路径。
            shutil.copyfile(ROOT/'scripts/export_local.py',folder/'src/导出.py')
            with Image.open(folder/'preview.png') as im:
                assert im.size==(w,h) and info['pass'] and info['focus_visible'] and ''.join(info['lines'])==brief['title']
                im.thumbnail((332,324));sheet.paste(im,(col*352+(352-im.width)//2,row*344+(344-im.height)//2))
            print(folder.name,info['title_size'],info['lines'])
    sheet.save(dst/'overview.png')


if __name__=='__main__':build(Path(sys.argv[1]))
