from pathlib import Path
import pymupdf as fitz

def create_paper(path:Path,title='Reading Across Languages: A Local Research Workflow',doi='10.12345/lm.fixture.2026'):
    path.parent.mkdir(parents=True,exist_ok=True)
    d=fitz.open()
    p=d.new_page(width=595,height=842)
    p.insert_text((45,60),title,fontsize=17)
    p.insert_text((45,88),'Lin Chen, Mei Wang | Self-authored acceptance document | 2026',fontsize=10)
    p.insert_text((45,110),'DOI: '+doi,fontsize=9)
    p.insert_text((45,155),'Abstract',fontsize=14)
    p.insert_textbox(fitz.Rect(45,175,550,235),'This self-authored document tests a local literature manager. It contains two columns, equations and a figure. No external copyrighted paper is used.',fontsize=11)
    for x,heading,paragraph in [(45,'1 Introduction','A local library keeps research documents accessible. A neural network can use an attention mechanism [1].'),(310,'2 Methods','Read the left column before the right column. The experiment preserves all source files. Accuracy is measured in percent [2].')]:
        p.insert_text((x,280),heading,fontsize=13)
        p.insert_textbox(fitz.Rect(x,300,x+235,370),paragraph,fontsize=11)
        p.insert_textbox(fitz.Rect(x,390,x+235,465),'Each paragraph has a stable identifier and a page reference. This paragraph tests layout extraction and translation checkpoints.',fontsize=11)
    p.draw_rect(fitz.Rect(55,530,265,640),color=(.3,.5,.4),fill=(.9,.96,.9))
    p.draw_line((65,620),(245,550),color=(.3,.5,.4),width=2)
    p.insert_text((65,663),'Figure 1. Original vector graphic.',fontsize=10)
    p.insert_text((320,550),'E = mc^2',fontsize=18)
    p.insert_text((320,585),'Accuracy = 95.2% [1, 2]',fontsize=12)
    p.insert_text((45,790),'Self-authored test fixture - not a published scientific finding.',fontsize=9)
    p=d.new_page(width=595,height=842)
    p.insert_text((45,65),'3 Results and Discussion',fontsize=17)
    p.insert_textbox(fitz.Rect(45,110,550,190),'The workflow saves reading progress, Markdown notes, and portable PDF files. Restarting the server must preserve every record. This is a generated acceptance fixture, not a real research publication.',fontsize=12)
    p.insert_text((45,240),'References',fontsize=14)
    p.insert_text((45,275),'[1] A self-authored reference marker.  [2] Another fixture marker.',fontsize=10)
    d.set_metadata({'title':title,'author':'Lin Chen; Mei Wang','keywords':'local library; neural network; testing'})
    d.save(path)
    d.close()
    return path
