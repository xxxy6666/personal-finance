import csv,platform,time
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date
from finance_service import Finance
from record_app.models import RecordInput
if __name__=='__main__':
    rows=[]
    with TemporaryDirectory() as directory:
        app=Finance(Path(directory)/'perf.db')
        try:
            app.register('perf_user','Perf12345','Perf12345');app.login('perf_user','Perf12345')
            cid=app.categories('expense')[0]['id'];source=RecordInput('expense','20.50',cid,date.today().isoformat(),'')
            for i in range(10):
                start=time.perf_counter();app.save_record(source);elapsed=time.perf_counter()-start
                rows.append(('保存',i+1,f'{elapsed*1000:.3f}',i+1))
            for i in range(10):
                start=time.perf_counter();found=app.search();elapsed=time.perf_counter()-start
                rows.append(('查询',i+1,f'{elapsed*1000:.3f}',len(found)))
        finally:app.close()
    path=Path(__file__).resolve().parent/'本机服务性能.csv'
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['系统',platform.platform(),'Python',platform.python_version()])
        writer.writerow(['操作','序号','耗时毫秒','当时记录数']);writer.writerows(rows)
    print('结果已保存：',path)
    print('仅测试临时小数据集的业务调用；GUI与需求规定数据规模须另行验收。')
