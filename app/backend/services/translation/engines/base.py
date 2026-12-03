CAPABILITIES={
    'llm':{'pause':True,'resume':True,'paragraphs':True,'progress_unit':'段'},
    'pdf2zh':{'pause':False,'resume':False,'paragraphs':False,'progress_unit':'%'}
}


def engine_of(job):
    return job.get('options',{}).get('engine','llm')
