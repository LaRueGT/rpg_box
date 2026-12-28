"""DirectGUI widget that renders a 3D scene into a nested UI frame."""

from itertools import count

from direct.gui.DirectFrame import DirectFrame
from direct.task import Task
from panda3d.core import GeomVertexReader, GeomVertexWriter, OrthographicLens, Point3, Texture


_TASK_IDS = count()


class Viewport3D(DirectFrame):
    """Render a scene to a texture card sized to this frame's screen bounds."""

    def __init__(self, *args, **kwargs):
        self._layout_parent = kwargs.get("parent")
        self.base = kwargs.pop("base", None)
        self.scene = kwargs.pop("scene", None)
        self.fill_parent = kwargs.pop("fillParent", False)
        self.pixel_height = int(kwargs.pop("pixelHeight", 480))
        self.lens_type = kwargs.pop("lensType", "perspective").lower()
        self.field_of_view = float(kwargs.pop("fieldOfView", 75))
        self.film_height = float(kwargs.pop("filmHeight", 24))
        self.near = float(kwargs.pop("near", 1))
        self.far = float(kwargs.pop("far", 1000))
        self.texture_name = kwargs.pop("textureName", "ui-viewport")
        self.clear_color = tuple(kwargs.pop("clearColor", (0, 0, 0, 1)))
        if self.base is None or self.scene is None:
            raise ValueError("Viewport3D requires explicit base and scene objects")
        if self.pixel_height < 1:
            raise ValueError("Viewport3D pixelHeight must be positive")
        if self.lens_type not in {"perspective", "orthographic"}:
            raise ValueError(f"Unsupported Viewport3D lens type: {self.lens_type!r}")
        if self.lens_type == "orthographic" and self.film_height <= 0:
            raise ValueError("Viewport3D filmHeight must be positive")

        kwargs.setdefault("frameColor", (0, 0, 0, 0))
        super().__init__(*args, **kwargs)
        self.initialiseoptions(Viewport3D)

        self._buffer = None
        self._camera = None
        self._art_card = None
        self._base_texcoords = None
        self._destroyed = False
        self._last_size = None
        self._last_aspect = None
        self.texture = Texture(self.texture_name)

        if self.fill_parent:
            self._fit_parent()
        width, height, aspect = self._target_dimensions()
        self._buffer = self.base.win.makeTextureBuffer(
            self.texture_name, width, height, self.texture,
        )
        if self._buffer is None:
            super().destroy()
            raise RuntimeError("Unable to create the 3D viewport buffer")
        self._buffer.setSort(-1)
        self._buffer.setClearColorActive(True)
        self._buffer.setClearColor(self.clear_color)
        self._camera = self.base.makeCamera(self._buffer, scene=self.scene)
        if self._camera is None:
            self.base.graphicsEngine.removeWindow(self._buffer)
            self._buffer = None
            super().destroy()
            raise RuntimeError("Unable to create the 3D viewport camera")
        self._configure_lens(aspect)

        self._create_texture_card()
        self._last_size = (width, height)
        self._last_aspect = aspect
        self._task_name = f"viewport-geometry-{next(_TASK_IDS)}"
        self.base.taskMgr.add(self._update_task, self._task_name)

    def _fit_parent(self):
        parent = self._layout_parent
        if parent is None or parent.isEmpty():
            raise ValueError("A fill-parent Viewport3D requires a DirectGUI parent")
        try:
            bounds = tuple(parent["frameSize"])
        except (KeyError, TypeError) as error:
            raise ValueError(
                "A fill-parent Viewport3D requires a parent with frameSize"
            ) from error
        frame_size = self["frameSize"]
        if frame_size is None or tuple(frame_size) != bounds:
            self["frameSize"] = bounds
        if tuple(self.getPos()) != (0, 0, 0):
            self.setPos(0, 0, 0)

    def _target_dimensions(self):
        left, right, bottom, top = self["frameSize"]
        matrix = self.getMat(self.base.aspect2d)
        corners = [
            matrix.xformPoint(Point3(x, 0, z))
            for x in (left, right)
            for z in (bottom, top)
        ]
        width = max(point.x for point in corners) - min(point.x for point in corners)
        height = max(point.z for point in corners) - min(point.z for point in corners)
        aspect = width / height if width > 0 and height > 0 else 1
        pixel_height = self.pixel_height
        pixel_width = max(1, round(pixel_height * aspect))
        return pixel_width, pixel_height, pixel_width / pixel_height

    def _sync_card_geometry(self):
        left, right, bottom, top = self["frameSize"]
        self._art_card.setScale((right - left) / 2, 1, (top - bottom) / 2)
        self._art_card.setPos((left + right) / 2, 0, (bottom + top) / 2)

    def _create_texture_card(self):
        self._art_card = self._buffer.getTextureCard()
        self._art_card.reparentTo(self)
        self._art_card.setLightOff()
        geom_node = self._art_card.find("**/+GeomNode").node()
        data = geom_node.modifyGeom(0).modifyVertexData()
        reader = GeomVertexReader(data, "texcoord")
        self._base_texcoords = []
        while not reader.isAtEnd():
            coordinate = reader.getData2f()
            self._base_texcoords.append((coordinate.x, coordinate.y))
        self._sync_texture_coordinates()
        self._sync_card_geometry()

    def _sync_texture_coordinates(self):
        geom_node = self._art_card.find("**/+GeomNode").node()
        data = geom_node.modifyGeom(0).modifyVertexData()
        max_u = max(u for u, _ in self._base_texcoords)
        max_v = max(v for _, v in self._base_texcoords)
        u_scale = (self._buffer.getXSize() / self.texture.getXSize()) / max_u
        v_scale = (self._buffer.getYSize() / self.texture.getYSize()) / max_v
        writer = GeomVertexWriter(data, "texcoord")
        for u, v in self._base_texcoords:
            writer.setData2f(u * u_scale, v * v_scale)

    def _configure_lens(self, aspect):
        if self.lens_type == "orthographic":
            lens = OrthographicLens()
            lens.setFilmSize(self.film_height * aspect, self.film_height)
            lens.setNearFar(self.near, self.far)
            self._camera.node().setLens(lens)
        else:
            lens = self._camera.node().getLens()
            lens.setFov(self.field_of_view)
            lens.setAspectRatio(aspect)
            lens.setNearFar(self.near, self.far)

    def sync_viewport(self):
        """Apply current parent/frame geometry to the texture and camera."""
        if self._destroyed or self._buffer is None:
            return
        if self.fill_parent:
            self._fit_parent()
        size = self._target_dimensions()
        width, height, aspect = size
        if size[:2] != self._last_size:
            self._buffer.setSize(width, height)
            self._sync_texture_coordinates()
            self._last_size = size[:2]
        if aspect != self._last_aspect:
            self._configure_lens(aspect)
            self._last_aspect = aspect
        self._sync_card_geometry()

    def _update_task(self, task):
        self.sync_viewport()
        return Task.cont

    def destroy(self):
        """Release camera, output, task and DirectGUI resources once."""
        if self._destroyed:
            return
        self._destroyed = True
        self.base.taskMgr.remove(self._task_name)
        if self._art_card is not None:
            self._art_card.removeNode()
            self._art_card = None
        if self._camera is not None:
            self._camera.removeNode()
            self._camera = None
        if self._buffer is not None:
            self.base.graphicsEngine.removeWindow(self._buffer)
            self._buffer = None
        super().destroy()
        self._base_texcoords = None
        self.texture = None
        self.scene = None
        self.base = None
        self._layout_parent = None