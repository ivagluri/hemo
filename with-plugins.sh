#!/bin/sh
# Builds Hemo's program with plugins in it. usage: with-plugins.sh OUT PLUGIN_FOLDER...
# Without any it is plain Hemo. The `main` that joins them is written to plugins/together, new each time.
set -eu
cd "$(dirname "$0")"
out=$1
shift
names="" deps="" fields="" starts="" n=0
for dir in "$@"; do
    name=$(basename "$dir")
    case $name in *[!a-z0-9_]* | [!a-z]*) echo "with-plugins.sh: a plugin's folder is named in small letters, digits and _, not $name" >&2; exit 1 ;; esac
    grep -q "name: \"$name\"" "$dir/package.blood" || { echo "with-plugins.sh: the name in $dir/package.blood has to be $name, like the folder's" >&2; exit 1; }
    names="$names $name"
    deps="$deps        Dep { name: \"$name\" }
"
    fields="$fields    a$n: $name.Plugin
"
    starts="$starts${starts:+, }a$n: $name.start()"
    n=$((n + 1))
done
echo "plugins:${names:- none}"

# One line for each plugin in a function that passes something on. usage: arms TEXT, with @ for the plugin and % for its name
arms() {
    k=0
    for name in $names; do
        echo "            $k => $1" | sed "s/@/p.a$k/; s/%/$name/"
        k=$((k + 1))
    done
    echo "            _ => $2"
}

mkdir -p plugins/together
cat > plugins/together/package.blood <<END
/// Written by with-plugins.sh. Changes here are lost.
Package {
    name: "together"
    entry: "together.main"
    deps: [
$deps        Dep { name: "app", caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler], allow_ffi: true }
        Dep { name: "hook" }
        Dep { name: "engine", caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "tls.awslc", source: .Blood, allow_ffi: true, caps: [.Fs, .Random] }
        Dep { name: "ui", source: .Blood, allow_ffi: true, allow_callbacks: ["blood_ui_live_relayout_cb"] }
    ]
}
END
cat > plugins/together/together.blood <<END
/// Written by with-plugins.sh. Changes here are lost.
namespace together

struct All {
$fields}

impl hook.Set for All {
    fn count(p: All) -> u64 { $n }
    fn name(p: All, i: u64) -> str {
        match i {
$(arms '"%"' '""')
        }
    }
    fn about(p: All, i: u64) -> str {
        match i {
$(arms '@.about()' '""')
        }
    }
    fn commands(p: All, i: u64) -> Vec<hook.Command> {
        match i {
$(arms '@.commands()' '[]')
        }
    }
    fn hear(mut p: All, i: u64, what: hook.Event, now: hook.Now) -> Vec<hook.Ask> {
        match i {
$(arms '@.hear(what, now)' '[]')
        }
    }
    fn look(p: All, i: u64, now: hook.Now) -> hook.Look {
        match i {
$(arms '@.look(now)' 'hook.Look {}')
        }
    }
}

fn all() -> All { All { $starts } }

pub fn main() -> u8 {
    provide { std.sys.Host, std.tasks.PoolTasks, http.DnsLookup, tls.awslc.Sys, tls.awslc.Live, http.Client.Reactor(app.network()), hemo.Sandbox.Native, ui.WindowHost, app.Shim, app.Wake } {
        let o = app.options(std.os.args())
        // A scripted run must not touch the person's own keys.
        if o.script.is_empty() { provide { hemo.Keyring.Native } { app.start(o, all()) } } else { provide { hemo.Keyring.Folder("\${o.script}.keys") } { app.start(o, all()) } }
    }
}
END
exec blood build together.main -o "$out"
