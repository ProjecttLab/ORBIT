// The launcher only unpacks the embedded runtime and starts the local app.
// Each build has its own directory, so switching versions leaves data intact.
package main

import (
	"archive/zip"
	"bytes"
	"crypto/ed25519"
	"crypto/sha256"
	_ "embed"
	"encoding/base64"
	"fmt"
	"io"
	"orbit.local/windows/internal/signature"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

//go:embed payload.zip
var payload []byte

func verify() bool {
	if len(os.Args) != 6 {
		return false
	}
	key, e1 := base64.StdEncoding.DecodeString(os.Args[2])
	sig, e2 := base64.StdEncoding.DecodeString(os.Args[3])
	data, e3 := os.ReadFile(os.Args[4])
	return e1 == nil && e2 == nil && e3 == nil && len(key) == ed25519.PublicKeySize && ed25519.Verify(key, signature.Message(os.Args[5], data), sig)
}

func unpack(root string) error {
	r, err := zip.NewReader(bytes.NewReader(payload), int64(len(payload)))
	if err != nil {
		return err
	}
	for _, f := range r.File {
		if !filepath.IsLocal(f.Name) {
			return fmt.Errorf("invalid file")
		}
		path := filepath.Join(root, f.Name)
		if err = os.MkdirAll(filepath.Dir(path), 0700); err != nil {
			return err
		}
		src, err := f.Open()
		if err != nil {
			return err
		}
		dst, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if err != nil {
			src.Close()
			return err
		}
		_, err = io.Copy(dst, src)
		closeErr := dst.Close()
		src.Close()
		if err != nil {
			return err
		}
		if closeErr != nil {
			return closeErr
		}
	}
	return nil
}
func run() error {
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	if len(setup) > 0 && !installedCopy(exe) {
		if len(os.Args) == 2 && os.Args[1] == "--smoke-test" {
			return fmt.Errorf("ORBIT has no matching installation")
		}
		return runWizard()
	}
	base := os.Getenv("LOCALAPPDATA")
	if base == "" {
		return fmt.Errorf("LOCALAPPDATA is missing")
	}
	builds := filepath.Join(base, "ORBIT", "builds")
	if err = os.MkdirAll(builds, 0700); err != nil {
		return err
	}
	hash := sha256.Sum256(payload)
	target := filepath.Join(builds, fmt.Sprintf("%x", hash[:12]))
	if _, err = os.Stat(target); os.IsNotExist(err) {
		tmp, err := os.MkdirTemp(builds, "stage-")
		if err != nil {
			return err
		}
		defer os.RemoveAll(tmp)
		if err = unpack(tmp); err != nil {
			return err
		}
		if err = os.Rename(tmp, target); err != nil {
			if _, e := os.Stat(target); e != nil {
				return err
			}
		}
	}
	child := exec.Command(filepath.Join(target, "pythonw.exe"), filepath.Join(target, "app.py"), "--launcher", exe)
	child.Dir = target
	if len(os.Args) == 2 && os.Args[1] == "--smoke-test" {
		child.Args = append(child.Args, "--smoke-test")
		if child.Run() != nil {
			os.Exit(1)
		}
		return nil
	}
	if len(os.Args) == 2 && os.Args[1] == "--startup" && installedCopy(exe) {
		child.Args = append(child.Args, "--startup")
	}
	return child.Start()
}
func main() {
	if len(os.Args) > 1 && os.Args[1] == "--verify" {
		if !verify() {
			os.Exit(1)
		}
		return
	}
	if err := run(); err != nil {
		if len(os.Args) > 1 {
			os.Exit(1)
		}
		msg, _ := syscall.UTF16PtrFromString(err.Error())
		name, _ := syscall.UTF16PtrFromString("ORBIT could not start")
		syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(msg)), uintptr(unsafe.Pointer(name)), 16)
	}
}
