import sys, zipfile, xml.etree.ElementTree as ET
p = r'c:\MAITREYEE\HSBC_WEBAPPS\AL_Hack_per\FinanceAI_Requirements_Specification.docx'
with zipfile.ZipFile(p) as z:
    xml = z.read('word/document.xml')
    root = ET.fromstring(xml)
    ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    texts = [node.text for node in root.findall('.//w:t', ns) if node.text]
    print('\n'.join(texts))
