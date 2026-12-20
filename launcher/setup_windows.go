package main

import (
	_ "embed"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

// The installed program has an empty setup section. The compatibility download
// also contains the full installer for older clients that just replace ORBIT.exe.
//
//go:embed setup.bin
var setup []byte

// Match the per-user Inno Setup registration, including custom install folders.
// The registry path is used for identification only. Never run a command from it.
func installedCopy(exe string) bool {
	subkey, _ := syscall.UTF16PtrFromString("Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\ProjecttLab.ORBIT.Desktop_is1")
	var key syscall.Handle
	if err := syscall.RegOpenKeyEx(syscall.HKEY_CURRENT_USER, subkey, 0, syscall.KEY_QUERY_VALUE, &key); err != nil {
		return false
	}
	defer syscall.RegCloseKey(key)
	name, _ := syscall.UTF16PtrFromString("InstallLocation")
	buf := make([]uint16, 32768)
	size := uint32(len(buf) * 2)
	var kind uint32
	if err := syscall.RegQueryValueEx(key, name, nil, &kind, (*byte)(unsafe.Pointer(&buf[0])), &size); err != nil || kind != syscall.REG_SZ {
		return false
	}
	dir := syscall.UTF16ToString(buf)
	if !filepath.IsAbs(dir) {
		return false
	}
	candidate, err := os.Stat(filepath.Join(dir, "ORBIT.exe"))
	current, curErr := os.Stat(exe)
	return err == nil && curErr == nil && os.SameFile(candidate, current)
}

func runWizard() error {
	dir, err := os.MkdirTemp("", "ORBIT-Setup-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	wizard := filepath.Join(dir, "ORBIT-Setup.exe")
	if err = os.WriteFile(wizard, setup, 0600); err != nil {
		return err
	}
	// Only forward a narrowly specified silent installation request (used in CI).
	var flags []string
	if len(os.Args) == 2 && os.Args[1] == "/VERYSILENT" {
		flags = []string{"/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"}
	}
	cmd := exec.Command(wizard, flags...)
	cmd.Dir = dir
	if err = cmd.Run(); err != nil {
		if exit, ok := err.(*exec.ExitError); ok && (exit.ExitCode() == 2 || exit.ExitCode() == 5) {
			return nil // User cancelled the wizard.
		}
		return err
	}
	return nil
}
