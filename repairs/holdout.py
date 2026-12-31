"""Three additional behavioural cases per fix. Kept out of every model request."""
import contextlib, io, json, sys
from pathlib import Path

def caught(error, f, *args):
    try: f(*args)
    except error: return True
    return False

def cases(c):
    if c=="cf2cbe2":
        from packaging.specifiers import Specifier
        for bound,allowed in [(">1.8rc2",True), ("<2b3",True), ("!=2a7",False)]:
            yield lambda: Specifier(bound).prereleases is allowed
    elif c=="524b701":
        from packaging import utils as u
        yield lambda: caught(u.InvalidWheelFilename,u.parse_wheel_filename,"pkg-X.Y-py3-none-any.whl")
        yield lambda: caught(u.InvalidSdistFilename,u.parse_sdist_filename,"pkg-xxx.zip")
        yield lambda: caught(u.InvalidSdistFilename,u.parse_sdist_filename,"abc-1.q.tar.gz")
    elif c=="55584fb":
        from packaging.markers import Marker,InvalidMarker
        yield lambda: caught(InvalidMarker,Marker,'(os_name == "nt") ignored')
        yield lambda: caught(InvalidMarker,Marker,'python_version == "3.9" )')
        yield lambda: Marker('os_name == "abc"').evaluate({"os_name":"abc"})
    elif c=="5c70ed4":
        from packaging.markers import Marker
        yield lambda: Marker('extra == ""').evaluate({"extra":None})
        yield lambda: Marker('extra == "docs"').evaluate({"extra":"docs"})
        yield lambda: not Marker('extra == "xyz"').evaluate({"extra":None})
    elif c in ("a79fb3a","11e62ee"):
        from humanize import naturalsize
        params=[(-1.0,False,"-1 Byte"),("-1",False,"-1 Byte"),(1,False,"1 Byte")] if c=="a79fb3a" else [
                (-8.85,False,"-8 Bytes"),("8.98",True,"8B"),(99.91,False,"99 Bytes")]
        for n,gnu,expected in params:
            yield lambda: naturalsize(n,gnu=gnu)==expected
    elif c=="e5a3976":
        from humanize import metric
        for n,precision,expected in [(42.74,0,"43"),(932.2,2,"932"),(32.03,3,"32.0")]:
            yield lambda: metric(n,precision=precision)==expected
    elif c=="8705e29":
        from humanize import intword
        for n,expected in [(-10**36,"-1000.0 decillion"),(999_998,"1.0 million"),(2*10**36,"2000.0 decillion")]:
            yield lambda: intword(n)==expected
    elif c=="ac6a2ac":
        from click import Group,Command,Option
        from click.shell_completion import ShellComplete
        leaf=Command("read",params=[Option(["--filter"])])
        nested=Group("show",commands=[leaf])
        root=Group("app",commands=[Group("repo",commands=[nested])])
        def options(args,prefix):
            return [v.value for v in ShellComplete(root,{},"app","_APP_COMPLETE").get_completions(args,prefix)]
        yield lambda: "read" in options(["repo","show"],"r")
        yield lambda: "--filter" in options(["repo","show","read"],"--f")
        yield lambda: "--help" in options(["repo","show","read"],"--")
    elif c=="4fd2fea":
        from click import Option
        yield lambda: Option(["--quiet"],is_flag=True,type=bool,default=False).flag_value is True
        yield lambda: Option(["--debug"],is_flag=True,type=bool,default=True).flag_value is False
        yield lambda: Option(["--format"],default="text").flag_value is None
    elif c in ("bf1e8be","61f8101"):
        from click import Command,Context,Option
        def helptext(opt,defaults=None):
            result=opt.get_help_record(Context(Command("ex"),default_map=defaults))
            return result[1]
        if c=="bf1e8be":
            opt=Option(["--cache/--no-cache"],default=True,show_default=True)
            yield lambda: "default: no-cache" in helptext(opt,{"cache":False})
            yield lambda: "default: cache" in helptext(opt,{"cache":True})
            yield lambda: "default: cache" in helptext(opt)
        else:
            def hint(x):return helptext(Option(["--title"],default=x,show_default=True))
            yield lambda: 'default: ""' in hint("")
            yield lambda: "default: 0" in hint(0)
            yield lambda: "default: raw" in hint("raw")
    elif c=="16b3830":
        from rich.table import Table
        def check(want,n):
            t=Table(highlight=want,show_header=False)
            t.add_row(*["word"]*n)
            return all(column.highlight is want for column in t.columns)
        yield lambda:check(False,3)
        yield lambda:check(True,1)
        yield lambda:check(True,4)
    elif c=="6055e2d":
        from dataclasses import dataclass,field
        from rich.pretty import pretty_repr
        @dataclass
        class Sample:
            a:int=42
            last:int=field(init=False)
            hidden:int=field(default=7,repr=False)
        obj=Sample()
        yield lambda:pretty_repr(obj)=="Sample(a=42)"
        obj.last=30
        yield lambda:"last=30" in pretty_repr(obj)
        yield lambda:"hidden" not in pretty_repr(obj)
    elif c=="5cb1035":
        from rich.text import Text
        for s,e in [("\aHi\b","Hi"),("1\r2\n","12\n"),("\tGo\v\f","\tGo")]:
            yield lambda: Text().append_tokens([(s,"bold")]).plain==e
    elif c=="06a7555":
        from rich.console import Console
        from rich.markdown import Markdown
        def lines(a,b):
            f=io.StringIO()
            con=Console(width=55,file=f,legacy_windows=False,color_system=None)
            con.print(Markdown("| x | y |\n| --- | --- |\n| "+a+" | "+b+" |\n| c | d |\n"))
            return len(f.getvalue().splitlines())
        for a,b in [("","z"),("abc",""),("","")]:
            yield lambda: lines(a,b)==lines("a","b")
    else:raise KeyError(c)

if __name__=="__main__":
    from checks import guard
    sys.addaudithook(guard)
    c,repo=sys.argv[1:]
    lib=Path.cwd() if repo=="rich" else Path.cwd()/"src"
    sys.path.insert(0,str(lib))
    checks=[]
    with contextlib.redirect_stdout(io.StringIO()):
        for f in cases(c):
            try: checks.append("pass" if f() else "wrong")
            except Exception as error: checks.append(type(error).__name__)
    assert len(checks)==3 and Path(sys.modules[repo].__file__).resolve().is_relative_to(lib.resolve())
    print(json.dumps(checks))
