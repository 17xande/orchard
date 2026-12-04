// VM-only substitute for the tablet's backlight hardware, not part of the product image.
// Like a real panel, it shows its brightness: the value goes into a page of RAM
// the VM's device tree reserves for it (compatible "orchard,vm-panel"), which
// the simulator window reads over QMP to darken the screen. Nothing in the
// guest's userspace takes part.
#include <linux/backlight.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/platform_device.h>

static struct platform_device *device;
static struct backlight_device *backlight;
static u32 *panel_memory;

static void vm_report(struct backlight_device *bd)
{
    // [0] brightness, [1] maximum, [2] a counter the window can watch.
    static u32 sequence;
    if (!panel_memory) return;
    WRITE_ONCE(panel_memory[0], backlight_get_brightness(bd));
    WRITE_ONCE(panel_memory[1], bd->props.max_brightness);
    WRITE_ONCE(panel_memory[2], ++sequence);
}

static int vm_update_status(struct backlight_device *bd)
{
    vm_report(bd);
    return 0;
}

static int vm_get_brightness(struct backlight_device *bd)
{
    return bd->props.brightness;
}

static const struct backlight_ops vm_ops = {
    .update_status = vm_update_status,
    .get_brightness = vm_get_brightness,
};

static void vm_panel_open(void)
{
    struct device_node *node = of_find_compatible_node(NULL, NULL, "orchard,vm-panel");
    struct resource area;
    if (!node) return;
    if (!of_address_to_resource(node, 0, &area))
        panel_memory = memremap(area.start, resource_size(&area), MEMREMAP_WB);
    of_node_put(node);
}

static void vm_panel_close(void)
{
    if (panel_memory) memunmap(panel_memory);
}

static int __init vm_backlight_init(void)
{
    struct backlight_properties props = {
        .type = BACKLIGHT_RAW,
        .max_brightness = 1023,
        .brightness = 731,
    };
    vm_panel_open();
    device = platform_device_register_simple("orchard-vm-backlight", -1, NULL, 0);
    if (IS_ERR(device)) { vm_panel_close(); return PTR_ERR(device); }
    backlight = backlight_device_register("20e200080.backlight", &device->dev,
                                         NULL, &vm_ops, &props);
    if (IS_ERR(backlight)) {
        int error = PTR_ERR(backlight);
        platform_device_unregister(device);
        vm_panel_close();
        return error;
    }
    vm_report(backlight);
    return 0;
}

static void __exit vm_backlight_exit(void)
{
    backlight_device_unregister(backlight);
    platform_device_unregister(device);
    vm_panel_close();
}
module_init(vm_backlight_init);
module_exit(vm_backlight_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Virtual backlight for the Orchard simulator");
