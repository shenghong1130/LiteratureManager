"""External PDFMathTranslate-next adapter (official async streaming API, 2.10.x).

Runs only inside PDF2ZH's independent environment. JSON event protocol uses a
prefix so upstream logs cannot be mistaken for progress. No API keys are needed
for SiliconFlowFree. No paid-service fallback is implemented.
"""
import argparse
import asyncio
import importlib.metadata
import json
import logging
import sys
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path


def emit(event):
    print('LM_EVENT '+json.dumps(event,ensure_ascii=True,default=str),flush=True)


class TranslationFailureHandler(logging.Handler):
    """BabelDOC can log failed futures yet still return a PDF with source text."""
    def emit(self,record):
        if record.levelno>=logging.WARNING and 'Exception in future' in record.getMessage():
            emit({'type':'translation_error','error':'PDF2ZH 段落请求最终失败，输出可能缺少译文'})


def versions():
    return {name:importlib.metadata.version(name) for name in ('pdf2zh-next','babeldoc')}


def local_proxy(base):
    """Upstream Ollama adapter has no think option; inject native API options.

    This per-worker loopback proxy has no external listener and forwards only
    the API routes required by Ollama. The official translator stays unmodified.
    """
    import httpx
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path not in ('/api/chat','/api/show'):self.send_error(404);return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<2_000_000:self.send_error(413);return
                data=json.loads(self.rfile.read(size))
                if self.path=='/api/chat':
                    data.update(think=False,stream=False,keep_alive='5m')
                    data['options']={**data.get('options',{}),'presence_penalty':0,'use_mmap':True,'num_ctx':4096,'num_thread':4,'num_predict':4096,'num_batch':32}
                with httpx.Client(timeout=1800,trust_env=False) as c:
                    r=c.post(base.rstrip('/')+self.path,json=data)
                self.send_response(r.status_code);self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(r.content)));self.end_headers();self.wfile.write(r.content)
            except Exception:self.send_error(502,'Local inference failed')
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server,f'http://127.0.0.1:{server.server_port}'


async def translate(request):
    logging.getLogger().addHandler(TranslationFailureHandler())
    from pdf2zh_next.config.model import SettingsModel
    from pdf2zh_next.config.translate_engine_model import OllamaSettings,SiliconFlowFreeSettings
    from pdf2zh_next.high_level import do_translate_async_stream
    options=request['options']
    proxy=None;host=options['api_base']
    if options['provider']=='ollama':proxy,host=local_proxy(host)
    engine=(OllamaSettings(ollama_model=options['model'],ollama_host=host,num_predict=4096)
            if options['provider']=='ollama' else SiliconFlowFreeSettings())
    settings=SettingsModel(translate_engine_settings=engine)
    settings.translation.output=request['output']
    settings.translation.lang_in='en';settings.translation.lang_out='zh'
    settings.translation.qps=1;settings.translation.pool_max_workers=1
    settings.translation.no_auto_extract_glossary=True
    settings.translation.custom_system_prompt='/no_think '+options['prompt']
    if options.get('glossary'):
        import csv
        glossary=Path(request['output'])/'glossary.csv'
        with glossary.open('w',encoding='utf-8',newline='') as f:
            w=csv.writer(f);w.writerow(['source','target']);w.writerows(options['glossary'].items())
        settings.translation.glossaries=str(glossary)
    settings.pdf.pages=','.join(map(str,request['pages']))
    settings.pdf.use_alternating_pages_dual=True
    settings.pdf.only_include_translated_page=False
    # Keep table graphics intact; avoid loading a second OCR model on this CPU.
    settings.pdf.translate_table_text=False
    settings.pdf.watermark_output_mode='no_watermark'
    async for event in do_translate_async_stream(settings,request['input']):
        if event['type']=='finish':
            result=event['translate_result']
            emit({'type':'finish','mono':str(result.mono_pdf_path),'dual':str(result.dual_pdf_path),
                  'seconds':result.total_seconds,'versions':versions()})
        elif event['type']=='error':emit({'type':'error','error':'PDF2ZH 官方接口处理失败，详见本机任务日志'})
        elif 'overall_progress' in event:
            emit({k:event[k] for k in ('type','overall_progress','stage','stage_progress','stage_current','stage_total') if k in event})


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--probe',action='store_true');parser.add_argument('request',nargs='?')
    args=parser.parse_args()
    if args.probe:
        from babeldoc.const import CACHE_FOLDER
        emit({'type':'probe','versions':versions(),'home':str(Path.home()),'babeldoc_cache':str(CACHE_FOLDER),
              'python':sys.executable,'babeldoc_assets_resolved':str(Path(CACHE_FOLDER).resolve()),
              'translation_cache':str(Path.home()/'.cache/pdf2zh_next/cache.v1.db')})
    else:
        try:asyncio.run(translate(json.loads(Path(args.request).read_text('utf-8'))))
        except KeyboardInterrupt:sys.exit(130)
        except Exception:
            import traceback
            traceback.print_exc();emit({'type':'error','error':'PDF2ZH 失败，请检查本机日志、资源下载及服务连接'});sys.exit(1)


if __name__=='__main__':main()
