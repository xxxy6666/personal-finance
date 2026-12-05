from datetime import date
import calendar
from pathlib import Path
from logging.handlers import TimedRotatingFileHandler
import logging
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from finance_service import Finance, money
from record_app.models import RecordInput, BusinessError

ROOT = Path(__file__).resolve().parent
(ROOT/'data').mkdir(exist_ok=True)
(ROOT/'logs').mkdir(exist_ok=True)
logger = logging.getLogger('finance')
logger.setLevel(logging.INFO)
handler = TimedRotatingFileHandler(ROOT/'logs/operations.log', when='midnight', backupCount=30, encoding='utf-8')
handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
logger.addHandler(handler)
# 清理30天前的轮转日志。
import time
for old in (ROOT/'logs').glob('operations.log.*'):
    if old.stat().st_mtime < time.time()-30*86400:
        old.unlink()


def audit(uid, action, obj, status):
    logger.info('用户=%s 操作=%s 对象=%s 状态=%s', uid, action, obj, status)


def gradient_color(position):
    position=max(0,min(1,position))
    top,bottom=(184,225,246),(247,204,215)
    rgb=[round(a+(b-a)*position) for a,b in zip(top,bottom)]
    return '#%02x%02x%02x'%tuple(rgb)


def shifted_month(year, month, offset):
    total=(year-1)*12+month-1+offset
    if not 0<=total<9999*12:
        return year,month
    return total//12+1,total%12+1


class DatePicker(ttk.Frame):
    def __init__(self,parent,variable,allow_empty=False,max_date=None,month_only=False):
        super().__init__(parent)
        self.variable,self.allow_empty=variable,allow_empty
        self.max_date,self.month_only=max_date,month_only
        self.popup=None
        entry=ttk.Entry(self,textvariable=variable,state='readonly',width=12)
        entry.pack(side='left',fill='x',expand=True)
        entry.bind('<Button-1>',lambda event:self.open())
        ttk.Button(self,text='选择',width=4,padding=(5,6),command=self.open).pack(side='left',padx=(4,0))

    def open(self):
        if self.popup is not None and self.popup.winfo_exists():
            self.popup.lift()
            return
        try:
            value=self.variable.get()
            selected=date.fromisoformat(value+'-01' if self.month_only else value)
        except (TypeError,ValueError):
            selected=date.today()
        owner=self.winfo_toplevel()
        previous=self.grab_current()
        popup=tk.Toplevel(owner)
        self.popup=popup
        popup.title('选择月份' if self.month_only else '选择日期')
        popup.transient(owner)
        popup.resizable(False,False)
        popup.configure(background='#edf4ff')
        popup.withdraw()
        content=ttk.Frame(popup,padding=12)
        content.pack()
        header=ttk.Frame(content)
        header.pack(fill='x',pady=(0,8))
        year=tk.StringVar(value=str(selected.year))
        month=tk.StringVar(value=str(selected.month))
        body=ttk.Frame(content)
        body.pack(fill='both')
        def close():
            if not popup.winfo_exists():return
            popup.grab_release()
            popup.destroy()
            self.popup=None
            if previous is not None and previous.winfo_exists():previous.grab_set()
        def choose(chosen):
            if self.max_date is not None and chosen>self.max_date:return
            self.variable.set(f'{chosen.year:04d}-{chosen.month:02d}' if self.month_only else chosen.isoformat())
            close()
            self.event_generate('<<DateSelected>>')
        def clear():
            self.variable.set('')
            close()
            self.event_generate('<<DateSelected>>')
        def render(event=None):
            y,m=int(year.get()),int(month.get())
            for child in body.winfo_children():child.destroy()
            if self.month_only:
                for number in range(1,13):
                    style='SelectedDay.TButton' if y==selected.year and number==selected.month else 'Day.TButton'
                    ttk.Button(body,text=f'{number}月',width=6,style=style,
                               command=lambda n=number:choose(date(y,n,1))).grid(row=(number-1)//4,column=(number-1)%4,padx=3,pady=4)
            else:
                for column,label in enumerate(['一','二','三','四','五','六','日']):
                    ttk.Label(body,text=label,anchor='center',width=4).grid(row=0,column=column,pady=(0,5))
                for row,week in enumerate(calendar.monthcalendar(y,m),1):
                    for column,number in enumerate(week):
                        if not number:continue
                        day=date(y,m,number)
                        style='SelectedDay.TButton' if day==selected else 'Day.TButton'
                        button=ttk.Button(body,text=str(number),width=3,style=style,command=lambda d=day:choose(d))
                        button.grid(row=row,column=column,padx=2,pady=2)
                        if self.max_date is not None and day>self.max_date:button.state(['disabled'])
            popup.update_idletasks()
            x=min(self.winfo_rootx(),popup.winfo_screenwidth()-popup.winfo_reqwidth()-12)
            below=self.winfo_rooty()+self.winfo_height()+5
            top=below if below+popup.winfo_reqheight()<popup.winfo_screenheight()-40 else self.winfo_rooty()-popup.winfo_reqheight()-5
            popup.geometry(f'+{max(0,x)}+{max(0,top)}')
        def move(offset):
            y,m=shifted_month(int(year.get()),int(month.get()),offset)
            year.set(str(y));month.set(str(m));render()
        ttk.Button(header,text='‹',width=3,command=lambda:move(-1)).pack(side='left')
        years=ttk.Spinbox(header,from_=1,to=9999,textvariable=year,width=5,state='readonly',command=render)
        years.pack(side='left',padx=(8,2))
        ttk.Label(header,text='年').pack(side='left')
        months=ttk.Combobox(header,textvariable=month,values=list(range(1,13)),state='readonly',width=3)
        months.pack(side='left',padx=(6,2));months.bind('<<ComboboxSelected>>',render)
        ttk.Label(header,text='月').pack(side='left',padx=(0,8))
        ttk.Button(header,text='›',width=3,command=lambda:move(1)).pack(side='right')
        footer=ttk.Frame(content);footer.pack(fill='x',pady=(10,0))
        ttk.Button(footer,text='本月' if self.month_only else '今天',command=lambda:choose(date.today())).pack(side='left')
        if self.allow_empty:ttk.Button(footer,text='不限日期',command=clear).pack(side='left',padx=5)
        ttk.Button(footer,text='取消',command=close).pack(side='right')
        popup.protocol('WM_DELETE_WINDOW',close)
        popup.bind('<Escape>',lambda event:close())
        render()
        popup.deiconify()
        popup.grab_set()
        popup.focus_set()


class App:
    def __init__(self, root, service):
        self.root, self.service = root, service
        root.title('个人财务记账与预算管理系统')
        root.geometry('1180x760')
        root.minsize(980, 650)
        root.option_add('*Font', ('Microsoft YaHei UI', 10))
        root.configure(background='#edf4ff')
        root.option_add('*TCombobox*Listbox.background', '#ffffff')
        root.option_add('*TCombobox*Listbox.foreground', '#293b5c')
        root.option_add('*TCombobox*Listbox.selectBackground', '#dceaff')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background='#edf4ff')
        style.configure('TLabel', background='#edf4ff', foreground='#293b5c')
        style.configure('TButton', padding=(12, 8), background='#f7dce9', foreground='#63475b', bordercolor='#edc6d9')
        style.map('TButton', background=[('pressed','#efbed5'),('active','#fbe9f1')])
        style.configure('Primary.TButton', background='#658ed8', foreground='#ffffff', bordercolor='#658ed8', padding=(14,10))
        style.map('Primary.TButton', background=[('pressed','#4a73bd'),('active','#7b9ee0')], foreground=[('active','#ffffff')])
        style.configure('Pink.TButton', background='#ecb4ce', foreground='#573c50', bordercolor='#ecb4ce', padding=(14,10))
        style.map('Pink.TButton', background=[('pressed','#df9dbb'),('active','#f3cbde')])
        style.configure('TEntry', fieldbackground='#ffffff', foreground='#293b5c', bordercolor='#cedcf2', padding=7)
        style.map('TEntry', bordercolor=[('focus','#7d9fe0')])
        style.configure('TCombobox', fieldbackground='#ffffff', background='#e2ecff', foreground='#293b5c', bordercolor='#cedcf2', padding=5)
        style.map('TCombobox', fieldbackground=[('readonly','#ffffff')], selectbackground=[('readonly','#dceaff')], selectforeground=[('readonly','#293b5c')])
        style.configure('Treeview', rowheight=31, font=('Microsoft YaHei UI',10), background='#ffffff', fieldbackground='#ffffff', foreground='#293b5c', bordercolor='#d7e3f5')
        style.map('Treeview', background=[('selected','#dce9ff')], foreground=[('selected','#244b88')])
        style.configure('Treeview.Heading', font=('Microsoft YaHei UI',10,'bold'), background='#f6dfeb', foreground='#69465c', padding=(8,7))
        style.map('Treeview.Heading',background=[('active','#efd0e0')])
        style.configure('TNotebook', background='#edf4ff', borderwidth=0)
        style.configure('TNotebook.Tab', padding=(16,8), font=('Microsoft YaHei UI',10), background='#e0eaff', foreground='#3c5888')
        style.map('TNotebook.Tab', background=[('selected','#f6dce9'),('active','#eaf1ff')], foreground=[('selected','#74465e')], padding=[('selected',(24,14))], font=[('selected',('Microsoft YaHei UI',12,'bold'))], expand=[('selected',(2,2,2,0))])
        style.configure('TLabelframe',background='#edf4ff',bordercolor='#d7dff2')
        style.configure('TLabelframe.Label',background='#edf4ff',foreground='#5f5280')
        style.configure('Horizontal.TProgressbar',background='#df9dbc',troughcolor='#dce9fb',bordercolor='#dce9fb')
        style.configure('Day.TButton',padding=(4,5),background='#ffffff',foreground='#354969')
        style.configure('SelectedDay.TButton',padding=(4,5),background='#658ed8',foreground='#ffffff')
        style.map('SelectedDay.TButton',background=[('active','#7b9ee0')],foreground=[('active','#ffffff')])
        style.configure('Card.TFrame',background='#ffffff')
        style.configure('Card.TLabel',background='#ffffff',foreground='#354969')
        style.configure('Hint.TLabel',background='#ffffff',foreground='#8a93a7',font=('Microsoft YaHei UI',9))
        style.configure('Mode.TLabel',background='#ffffff',foreground='#a66a88',font=('Microsoft YaHei UI',11))
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.login_view()

    def run(self, function):
        try:
            return function()
        except (ValueError, BusinessError) as error:
            self.service.event('输入校验', '-', '失败')
            messagebox.showerror('请检查输入', str(error), parent=self.root)
        except sqlite3.Error:
            self.service.event('数据库操作', '-', '失败')
            messagebox.showerror('操作失败', '数据库操作失败，请重试；请保留数据文件供维护检查。', parent=self.root)

    def clear(self):
        for child in self.root.winfo_children():
            child.destroy()

    def button(self, parent, text, command):
        button = ttk.Button(parent, text=text, command=lambda: self.run(command))
        button.pack(side='left', padx=4)
        return button

    def login_view(self):
        self.clear()
        self.is_register_mode = False
        background = tk.Canvas(self.root, background='#edf4ff', highlightthickness=0)
        background.place(x=0, y=0, relwidth=1, relheight=1)
        def decorate(event):
            background.delete('gradient')
            w,h=event.width,event.height
            steps=min(h,512)
            for i in range(steps):
                color=gradient_color(i/max(1,steps-1))
                y0=i*h/steps
                y1=(i+1)*h/steps+1
                background.create_rectangle(0,y0,w,y1,fill=color,outline='',tags='gradient')
        background.bind('<Configure>', decorate)
        border = tk.Frame(self.root,background='#ffffff',highlightbackground='#d9e3f5',highlightthickness=1)
        border.place(relx=.5,rely=.5,anchor='center')
        box = ttk.Frame(border, padding=(38,28),style='Card.TFrame')
        box.pack()
        ttk.Label(box,text='个人财务记账与预算管理',style='Card.TLabel',font=('Microsoft YaHei UI',20,'bold')).pack(pady=(0,8))
        self.auth_mode_label=ttk.Label(box,text='登录账号',style='Mode.TLabel')
        self.auth_mode_label.pack(pady=(0,22))
        self.account, self.password, self.confirm = tk.StringVar(), tk.StringVar(), tk.StringVar()
        ttk.Label(box,text='账号',style='Card.TLabel').pack(anchor='w',pady=(0,5))
        account_entry=ttk.Entry(box,textvariable=self.account,width=40)
        account_entry.pack(fill='x')
        ttk.Label(box,text='3～20位英文字母、数字或下划线，区分大小写',style='Hint.TLabel').pack(anchor='w',pady=(4,14))
        ttk.Label(box,text='密码',style='Card.TLabel').pack(anchor='w',pady=(0,5))
        password_entry=ttk.Entry(box,textvariable=self.password,show='*',width=40)
        password_entry.pack(fill='x')
        ttk.Label(box,text='8～32位',style='Hint.TLabel').pack(anchor='w',pady=(4,0))
        self.confirm_frame=ttk.Frame(box,style='Card.TFrame')
        ttk.Label(self.confirm_frame,text='确认密码',style='Card.TLabel').pack(anchor='w',pady=(0,5))
        self.confirm_entry=ttk.Entry(self.confirm_frame,textvariable=self.confirm,show='*',width=40)
        self.confirm_entry.pack(fill='x')
        ttk.Label(self.confirm_frame,text='再次输入密码，须与上方一致',style='Hint.TLabel').pack(anchor='w',pady=(4,0))
        self.auth_actions=ttk.Frame(box,style='Card.TFrame')
        self.auth_actions.pack(fill='x',pady=(24,0))
        self.auth_primary=ttk.Button(self.auth_actions,text='登录',style='Primary.TButton',command=lambda:self.run(self.login))
        self.auth_primary.pack(side='left',fill='x',expand=True,padx=(0,6))
        self.auth_secondary=ttk.Button(self.auth_actions,text='注册新账号',style='Pink.TButton',command=lambda:self.show_registration(True))
        self.auth_secondary.pack(side='left',fill='x',expand=True,padx=(6,0))
        account_entry.bind('<Return>',lambda event:password_entry.focus_set())
        password_entry.bind('<Return>',lambda event:self.confirm_entry.focus_set() if self.is_register_mode else self.run(self.login))
        self.confirm_entry.bind('<Return>',lambda event:self.run(self.register))
        account_entry.focus_set()

    def show_registration(self, enabled):
        self.is_register_mode = enabled
        self.confirm.set('')
        if enabled:
            self.confirm_frame.pack(fill='x',pady=(14,0),before=self.auth_actions)
            self.auth_mode_label.configure(text='注册新账号')
            self.auth_primary.configure(text='确认注册',command=lambda:self.run(self.register))
            self.auth_secondary.configure(text='返回登录',command=lambda:self.show_registration(False))
        else:
            self.confirm_frame.pack_forget()
            self.auth_mode_label.configure(text='登录账号')
            self.auth_primary.configure(text='登录',command=lambda:self.run(self.login))
            self.auth_secondary.configure(text='注册新账号',command=lambda:self.show_registration(True))

    def register(self):
        self.service.register(self.account.get(), self.password.get(), self.confirm.get())
        self.password.set('')
        self.show_registration(False)
        messagebox.showinfo('注册成功', '账号已创建，请输入密码登录。',parent=self.root)

    def login(self):
        self.service.login(self.account.get(), self.password.get())
        self.password.set(''); self.confirm.set('')
        self.home()

    def logout(self):
        self.service.logout()
        self.rows = {}; self.category_rows = []
        self.login_view()

    def tree(self, parent, columns, widths):
        frame = ttk.Frame(parent)
        frame.pack(fill='both', expand=True, pady=8)
        tree = ttk.Treeview(frame, columns=columns, show='headings', selectmode='browse')
        for name, width in zip(columns, widths):
            tree.heading(name, text=name)
            tree.column(name, width=width, minwidth=60)
        scroll = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y'); tree.pack(fill='both', expand=True)
        return tree

    def home(self):
        self.clear()
        top = ttk.Frame(self.root, padding=(18, 12)); top.pack(fill='x')
        ttk.Label(top, text='个人财务', font=('Microsoft YaHei UI', 20, 'bold')).pack(side='left')
        ttk.Label(top, text='   当前用户：'+self.service.user['username']).pack(side='left', padx=12)
        ttk.Button(top, text='退出登录', command=lambda:self.run(self.logout)).pack(side='right')
        self.notice = tk.StringVar(value='欢迎使用。请先新增一笔收入或支出。')
        ttk.Label(self.root, textvariable=self.notice, padding=(20, 6)).pack(fill='x')
        notebook = ttk.Notebook(self.root); notebook.pack(fill='both', expand=True, padx=16, pady=8)
        record_tab, category_tab, stat_tab = [ttk.Frame(notebook, padding=12) for _ in range(3)]
        for tab, title in [(record_tab,'收支记录与账单查询'),(category_tab,'分类管理'),(stat_tab,'月度预算与统计')]:
            notebook.add(tab,text=title)
        actions = ttk.Frame(record_tab); actions.pack(fill='x')
        self.button(actions, '＋ 新增记录', lambda:self.edit_record())
        self.button(actions, '修改选中记录', lambda:self.edit_record(self.selected_record()))
        self.button(actions, '删除选中记录', self.delete_record)
        self.button(actions, '刷新', self.refresh)
        filters = ttk.Frame(record_tab); filters.pack(fill='x', pady=10)
        self.start, self.end, self.kind = tk.StringVar(), tk.StringVar(), tk.StringVar(value='全部')
        ttk.Label(filters,text='开始日期').grid(row=0,column=0,padx=(0,5),sticky='w')
        DatePicker(filters,self.start,allow_empty=True).grid(row=0,column=1,padx=(0,16),sticky='w')
        ttk.Label(filters,text='结束日期').grid(row=0,column=2,padx=(0,5),sticky='w')
        DatePicker(filters,self.end,allow_empty=True).grid(row=0,column=3,padx=(0,16),sticky='w')
        ttk.Label(filters,text='类型').grid(row=0,column=4,padx=(0,5),sticky='w')
        ttk.Combobox(filters,textvariable=self.kind,values=['全部','收入','支出'],state='readonly',width=6).grid(row=0,column=5,sticky='w')
        ttk.Label(filters,text='类别').grid(row=1,column=0,pady=(10,0),sticky='w')
        self.filter_category=ttk.Combobox(filters,state='readonly',width=22)
        self.filter_category.grid(row=1,column=1,pady=(10,0),sticky='w')
        query_actions=ttk.Frame(filters);query_actions.grid(row=1,column=2,columnspan=4,pady=(10,0),sticky='w')
        self.button(query_actions,'查询',self.refresh_records)
        self.button(query_actions,'重置',self.reset_filters)
        ttk.Label(record_tab,text='日期留空表示不限。条件只影响账单列表，不影响整月预算和统计。').pack(anchor='w')
        self.record_tree = self.tree(record_tab,['编号','日期','类型','金额（元）','类别','备注'],[60,115,70,110,120,360])
        self.record_tree.bind('<Double-1>',lambda e:self.run(lambda:self.edit_record(self.selected_record())))
        cat_actions = ttk.Frame(category_tab); cat_actions.pack(fill='x')
        self.cat_kind = ttk.Combobox(cat_actions,values=['支出','收入'],state='readonly',width=8)
        self.cat_kind.set('支出'); self.cat_kind.pack(side='left')
        self.cat_name = ttk.Entry(cat_actions,width=22); self.cat_name.pack(side='left',padx=8)
        self.button(cat_actions,'新增分类',self.add_category)
        self.button(cat_actions,'修改选中名称',self.rename_category)
        self.button(cat_actions,'删除选中分类',self.delete_category)
        ttk.Label(category_tab,text='已被记录使用的分类不能直接删除；改名后历史账单仍保留关联。').pack(anchor='w',pady=10)
        self.category_tree = self.tree(category_tab,['编号','类型','名称'],[90,130,500])
        period = ttk.Frame(stat_tab); period.pack(fill='x')
        ttk.Label(period,text='统计月份').pack(side='left')
        self.month_value=tk.StringVar(value=date.today().strftime('%Y-%m'))
        DatePicker(period,self.month_value,month_only=True).pack(side='left',padx=8)
        self.button(period,'查看该月',self.refresh_summary)
        self.month_title=tk.StringVar();ttk.Label(stat_tab,textvariable=self.month_title,font=('Microsoft YaHei UI',17,'bold')).pack(anchor='w',pady=18)
        budget = ttk.LabelFrame(stat_tab,text='月度总支出预算',padding=12);budget.pack(fill='x')
        self.budget_input = ttk.Entry(budget,width=18);self.budget_input.pack(side='left')
        self.button(budget,'设置/修改预算',self.save_budget)
        self.budget_status=tk.StringVar();ttk.Label(stat_tab,textvariable=self.budget_status).pack(anchor='w',pady=12)
        self.progress=ttk.Progressbar(stat_tab,maximum=100);self.progress.pack(fill='x')
        ttk.Label(stat_tab,text='分类支出统计（该账号所选月份全部有效记录）').pack(anchor='w',pady=(18,0))
        self.stat_tree=self.tree(stat_tab,['支出类别','支出金额（元）','占当月支出比例'],[330,200,230])
        self.refresh()

    def reset_filters(self):
        self.start.set('');self.end.set('');self.kind.set('全部');self.filter_category.current(0)
        self.refresh_records()

    def refresh(self):
        self.category_rows = self.service.categories()
        self.filter_category.configure(values=['全部分类']+[f"{r['id']} · {r['name']}（{'收入' if r['kind']=='income' else '支出'}）" for r in self.category_rows])
        self.filter_category.current(0)
        for item in self.category_tree.get_children():self.category_tree.delete(item)
        for r in self.category_rows:self.category_tree.insert('', 'end', iid=str(r['id']), values=(r['id'],'收入' if r['kind']=='income' else '支出',r['name']))
        self.refresh_records();self.refresh_summary()

    def refresh_records(self):
        index=self.filter_category.current()
        category_id=self.category_rows[index-1]['id'] if index>0 else None
        rows=self.service.search(self.start.get(),self.end.get(),{'收入':'income','支出':'expense'}.get(self.kind.get()),category_id)
        for item in self.record_tree.get_children():self.record_tree.delete(item)
        self.rows={r['id']:r for r in rows}
        for r in rows:self.record_tree.insert('', 'end', iid=str(r['id']),values=(r['id'],r['occurred_on'],'收入' if r['kind']=='income' else '支出',money(r['amount_fen']),r['category_name'],r['remark']))
        self.notice.set(f'当前账单共 {len(rows)} 条。统计页始终按整月计算。')

    def selected_record(self):
        selected=self.record_tree.selection()
        if not selected:raise ValueError('请先在账单列表中选中一条记录')
        return self.rows[int(selected[0])]

    def edit_record(self, record=None):
        dialog=tk.Toplevel(self.root);dialog.title('修改记录' if record else '新增记录');dialog.geometry('480x530');dialog.minsize(480,530);dialog.transient(self.root);dialog.grab_set()
        box=ttk.Frame(dialog,padding=20);box.pack(fill='both',expand=True)
        kind=tk.StringVar(value='收入' if record and record['kind']=='income' else '支出')
        amount=tk.StringVar(value=money(record['amount_fen']) if record else '')
        occurred=tk.StringVar(value=record['occurred_on'] if record else date.today().isoformat())
        remark=tk.StringVar(value=record['remark'] if record else '')
        ttk.Label(box,text='收支类型').pack(anchor='w');kind_box=ttk.Combobox(box,textvariable=kind,values=['支出','收入'],state='readonly');kind_box.pack(fill='x',pady=5)
        ttk.Label(box,text='类别（必填）').pack(anchor='w');cat=ttk.Combobox(box,state='readonly');cat.pack(fill='x',pady=5)
        options=[]
        def update_categories(event=None):
            options[:]=self.service.categories('income' if kind.get()=='收入' else 'expense')
            cat.configure(values=[r['name'] for r in options]);cat.set('')
            if options:cat.current(0)
            if record:
                for i,r in enumerate(options):
                    if r['id']==record['category_id']:cat.current(i)
        kind_box.bind('<<ComboboxSelected>>',update_categories);update_categories()
        ttk.Label(box,text='金额（元，最多两位小数）').pack(anchor='w')
        ttk.Entry(box,textvariable=amount).pack(fill='x',pady=5)
        ttk.Label(box,text='发生日期').pack(anchor='w')
        DatePicker(box,occurred,max_date=date.today()).pack(fill='x',pady=5)
        ttk.Label(box,text='备注（选填，最多200字）').pack(anchor='w')
        ttk.Entry(box,textvariable=remark).pack(fill='x',pady=5)
        def save():
            if cat.current()<0:raise ValueError('请先建立并选择类别')
            source=RecordInput('income' if kind.get()=='收入' else 'expense',amount.get(),options[cat.current()]['id'],occurred.get(),remark.get())
            result=self.service.save_record(source,record['id'] if record else None)
            dialog.destroy();self.refresh();self.notice.set('保存成功，涉及月份：'+ '、'.join(result['affected_months']))
        actions=ttk.Frame(box);actions.pack(pady=12)
        self.button(actions,'保存',save);ttk.Button(actions,text='取消',command=dialog.destroy).pack(side='left',padx=5)

    def delete_record(self):
        row=self.selected_record()
        if messagebox.askyesno('确认删除',f"删除 {row['occurred_on']} 的 {money(row['amount_fen'])} 元记录？"):
            self.service.delete_record(row['id']);self.refresh();self.notice.set('删除成功')

    def selected_category(self):
        selected=self.category_tree.selection()
        if not selected:raise ValueError('请先选中分类')
        return next(r for r in self.category_rows if r['id']==int(selected[0]))

    def add_category(self):
        self.service.category_save(self.cat_name.get(),'income' if self.cat_kind.get()=='收入' else 'expense')
        self.cat_name.delete(0,'end');self.refresh()

    def rename_category(self):
        row=self.selected_category()
        name=simpledialog.askstring('分类改名','新名称（不改变所属类型）：',initialvalue=row['name'],parent=self.root)
        if name is not None:self.service.category_save(name,row['kind'],row['id']);self.refresh()

    def delete_category(self):
        row=self.selected_category()
        if messagebox.askyesno('确认删除',f"删除分类“{row['name']}”？"):
            self.service.category_delete(row['id']);self.refresh()

    def refresh_summary(self):
        s=self.service.summary(self.month_value.get())
        self.month_title.set(f"{self.month_value.get()}    收入 ¥{money(s['income'])}    支出 ¥{money(s['expense'])}    结余 ¥{money(s['balance'])}")
        self.budget_input.delete(0,'end')
        if s['budget'] is None:
            self.budget_status.set('预算状态：未设置。可选择设置月度总预算。');self.progress['value']=0
        else:
            self.budget_input.insert(0,money(s['budget']))
            self.budget_status.set(f"预算 ¥{money(s['budget'])}    已支出 ¥{money(s['expense'])}    剩余 ¥{money(s['remaining'])}    使用 {s['percent']:.2f}%    状态：{s['state']}（超支仍可记账）")
            self.progress['value']=min(s['percent'],100)
        for item in self.stat_tree.get_children():self.stat_tree.delete(item)
        for r in s['categories']:self.stat_tree.insert('', 'end',values=(r['name'],money(r['amount']),f"{r['percent']:.2f}%"))

    def save_budget(self):
        self.service.budget_save(self.month_value.get(),self.budget_input.get())
        self.refresh_summary();self.notice.set('预算保存成功')

    def close(self):
        self.service.close();self.root.destroy()


def main():
    root=tk.Tk()
    try:
        service=Finance(ROOT/'data/finance.db',audit)
    except sqlite3.Error:
        messagebox.showerror('数据库无法打开','请保留data目录并检查数据库，不能继续写入。',parent=root)
        root.destroy();return
    App(root,service)
    root.mainloop()

if __name__=='__main__':
    main()
