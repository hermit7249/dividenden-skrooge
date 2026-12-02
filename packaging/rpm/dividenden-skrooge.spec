Name:           dividenden-skrooge
Version:        0.1.0
Release:        1%{?dist}
Summary:        Dividend and portfolio tracker with native PySide6 GUI and Web UI
License:        MIT
URL:            https://github.com/donoM54/dividenden_skrooge
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
Requires:       python3 >= 3.10, python3-pyside6

%description
Dividenden Skrooge manages dividend assets, payouts, depots, brokers,
projections, and news sources using a local SQLite database.

%prep
%autosetup -n %{name}-%{version}

%build

%install
mkdir -p %{buildroot}%{_datadir}/%{name}
mkdir -p %{buildroot}%{_bindir}
mkdir -p %{buildroot}%{_datadir}/applications

cp -r core db ui web main.py web_server.py %{buildroot}%{_datadir}/%{name}/
if [ -d assets ]; then
    cp -r assets %{buildroot}%{_datadir}/%{name}/
fi

cat <<'BIN_EOF' > %{buildroot}%{_bindir}/dividenden-skrooge
#!/usr/bin/env sh
exec python3 %{_datadir}/%{name}/main.py "$@"
BIN_EOF
chmod 0755 %{buildroot}%{_bindir}/dividenden-skrooge

if [ -f de.nbxhome.divipulse.desktop ]; then
    cp de.nbxhome.divipulse.desktop %{buildroot}%{_datadir}/applications/dividenden-skrooge.desktop
fi

%files
%{_bindir}/dividenden-skrooge
%{_datadir}/%{name}
%{_datadir}/applications/dividenden-skrooge.desktop

%changelog
* Wed Dec 02 2026 donoM54 <donoM54@users.noreply.github.com> - 0.1.0-1
- Initial RPM packaging for native desktop distribution
