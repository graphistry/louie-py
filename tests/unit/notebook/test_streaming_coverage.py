"""Tests to improve coverage of streaming.py module."""

from unittest.mock import Mock, patch

import pytest

from louieai.notebook.streaming import StreamingDisplay


class TestStreamingDisplayCoverage:
    """Test additional StreamingDisplay functionality for coverage."""

    def test_format_warning_line(self):
        """Test formatting of WarningLine elements."""
        display = StreamingDisplay()

        elem = {"type": "WarningLine", "text": "This is a warning message"}

        result = display._format_element(elem)
        assert "⚠️" in result
        assert "This is a warning message" in result
        assert "color: #ff8800" in result

    def test_format_error_line(self):
        """Test formatting of ErrorLine elements."""
        display = StreamingDisplay()

        elem = {"type": "ErrorLine", "text": "This is an error message"}

        result = display._format_element(elem)
        assert "❌" in result
        assert "This is an error message" in result
        assert "color: #cc0000" in result

    def test_format_code_element(self):
        """Test formatting of CodeElement."""
        display = StreamingDisplay()

        # Test with 'code' field
        elem = {
            "type": "CodeElement",
            "code": "def hello():\n    return 'world'",
            "language": "python",
        }

        result = display._format_element(elem)
        assert "<pre" in result
        assert "<code>" in result
        assert "def hello():" in result
        assert "return 'world'" in result
        assert "style='background: #f5f5f5" in result
        assert "style=.background" not in result

        # Test with 'text' field fallback
        elem2 = {"type": "CodeElement", "text": "print('hello')"}

        result2 = display._format_element(elem2)
        assert "print('hello')" in result2

        unsafe_result = display._format_element(
            {"type": "CodeElement", "code": "<script>alert(1)</script>"}
        )
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_result
        assert "<script>" not in unsafe_result

    def test_format_graph_element_with_graphistry(self):
        """Test formatting of GraphElement with Graphistry integration."""
        mock_client = Mock()
        mock_client.plot = Mock(
            return_value=Mock(
                _repr_html_=Mock(return_value="<iframe>Graph visualization</iframe>")
            )
        )
        graphistry_client = mock_client._auth_manager._graphistry_client
        graphistry_client.client_protocol_hostname.return_value = "hub.graphistry.com"
        graphistry_client.protocol.return_value = "https"

        display = StreamingDisplay(client=mock_client)

        elem = {
            "type": "GraphElement",
            "value": {"dataset_id": "graph_123"},
            "nodes": [{"id": 1}],
            "edges": [{"source": 0, "target": 1}],
        }

        result = display._format_element(elem)
        assert "graph_123" in result  # dataset_id should be in URL

    def test_format_graph_element_without_graphistry(self):
        """Test formatting of GraphElement without Graphistry."""
        display = StreamingDisplay()

        elem = {
            "type": "graph",
            "dataset_id": "graph_456",
            "nodes": [{"id": 1}],
            "edges": [],
        }

        result = display._format_element(elem)
        assert "graph_456" in result  # dataset_id should be in result

    def test_format_base64_image_element(self):
        """Test formatting of Base64ImageElement."""
        display = StreamingDisplay()

        elem = {
            "type": "Base64ImageElement",
            "src": "data:image/png;base64,iVBORw0KGgo=",
            "width": 300,
            "height": 200,
        }

        result = display._format_element(elem)
        assert "<img" in result
        assert "data:image/png;base64" in result
        assert "width: 300px" in result
        assert "height: 200px" in result

    def test_format_binary_element_image(self):
        """Test formatting of BinaryElement with image content."""
        display = StreamingDisplay()

        elem = {
            "type": "BinaryElement",
            "url": "/api/file/123",
            "content_type": "image/png",
            "filename": "screenshot.png",
            "size": 1024,
        }

        result = display._format_element(elem)
        assert "<img" in result
        assert "Download screenshot.png" in result
        assert "📥" in result

    def test_format_binary_element_non_image(self):
        """Test formatting of BinaryElement with non-image content."""
        display = StreamingDisplay()

        elem = {
            "type": "BinaryElement",
            "url": "/api/file/456",
            "content_type": "application/pdf",
            "filename": "report.pdf",
            "size": 1048576,  # 1MB
        }

        result = display._format_element(elem)
        assert "📎 report.pdf" in result
        assert "1.0 MB" in result
        assert "Download" in result

    @pytest.mark.parametrize(
        ("url", "include_data"),
        [(None, True), ("", True), ("missing", True), (None, False)],
        ids=["url-none", "url-empty", "url-missing", "no-data"],
    )
    def test_format_inline_binary_element_without_url(self, url, include_data):
        """Inline binary files show a neutral filename, type, and size line."""
        display = StreamingDisplay()
        elem = {
            "type": "BinaryElement",
            "content_type": "application/pdf",
            "filename": "document.pdf",
            "size": 193,
        }
        if url != "missing":
            elem["url"] = url
        if include_data:
            elem["data"] = "aW5saW5lIGZpbGU="

        result = display._format_element(elem)

        assert "📎 document.pdf" in result
        assert "application/pdf, 193 B" in result
        assert "File unavailable" not in result
        assert "data:" not in result
        assert "aW5saW5lIGZpbGU=" not in result
        assert "href=" not in result

    def test_format_inline_binary_element_escapes_filename(self):
        """Inline binary filenames are escaped before entering the HTML card."""
        display = StreamingDisplay()
        elem = {
            "type": "BinaryElement",
            "url": None,
            "data": "aW5saW5lIGZpbGU=",
            "content_type": '"><img src=x onerror=alert(1)>',
            "filename": '"><img src=x onerror=alert(1)>',
            "size": 193,
        }

        result = display._format_element(elem)

        assert "📎" in result
        assert "File unavailable" not in result
        assert "<img src=x" not in result
        assert "&lt;img src=x onerror=alert(1)&gt;" in result
        assert "aW5saW5lIGZpbGU=" not in result

    def test_format_inline_binary_element_formats_human_size(self):
        """Inline file sizes reuse the existing human-readable size format."""
        result = StreamingDisplay()._format_element(
            {
                "type": "BinaryElement",
                "url": None,
                "content_type": "application/pdf",
                "filename": "document.pdf",
                "size": 2048,
            }
        )

        assert "2.0 KB" in result

    @pytest.mark.parametrize("url", [None, "/file"], ids=["inline", "linked"])
    def test_format_binary_element_defaults_null_filename(self, url):
        """A null filename uses the safe default in both rendering branches."""
        result = StreamingDisplay()._format_element(
            {
                "type": "BinaryElement",
                "url": url,
                "content_type": "application/pdf",
                "filename": None,
                "size": 193,
            }
        )

        assert "download" in result
        assert "None" not in result

    def test_format_markdown_element(self):
        """Test formatting of MarkdownElement."""
        display = StreamingDisplay()

        elem = {
            "type": "MarkdownElement",
            "markdown": "# Hello\n\nThis is **bold** text.",
        }

        # MarkdownElement not explicitly handled - falls to default
        result = display._format_element(elem)
        assert "MarkdownElement" in result

    def test_format_markdown_element_no_markdown_lib(self):
        """Test MarkdownElement when markdown library is not available."""
        display = StreamingDisplay()

        elem = {"type": "MarkdownElement", "markdown": "# Hello World"}

        # The MarkdownElement type is not explicitly handled, falls to default
        result = display._format_element(elem)
        # Should fall through to default handler
        assert "MarkdownElement" in result

    def test_format_table_element(self):
        """Test formatting of TableElement."""
        display = StreamingDisplay()

        elem = {
            "type": "TableElement",
            "headers": ["Name", "Age"],
            "rows": [["Alice", "30"]],
        }

        # TableElement is not explicitly handled, falls to default
        result = display._format_element(elem)
        assert "TableElement" in result

    def test_format_json_element(self):
        """Test formatting of JSONElement."""
        display = StreamingDisplay()

        elem = {"type": "JSONElement", "data": {"key": "value"}}

        # JSONElement is not explicitly handled, falls to default
        result = display._format_element(elem)
        assert "JSONElement" in result

    def test_format_unknown_element(self):
        """Test formatting of unknown element types."""
        display = StreamingDisplay()

        elem = {"type": "UnknownType", "text": "some text"}

        result = display._format_element(elem)
        assert "UnknownType" in result
        assert "some text" in result

    def test_update_method(self):
        """Test update method."""
        display = StreamingDisplay()

        # Test thread_id update
        data = {"dthread_id": "thread_123"}
        display.update(data)
        assert display.thread_id == "thread_123"

        # Test payload update
        data2 = {"payload": {"id": "1", "type": "text", "text": "Hello"}}
        display.update(data2)
        assert "1" in display.elements_by_id
        assert display.elements_by_id["1"]["text"] == "Hello"

    def test_render_html(self):
        """Test HTML rendering."""
        display = StreamingDisplay()
        display.thread_id = "thread_123"

        display.elements_by_id = {
            "1": {"type": "text", "text": "Hello"},
            "2": {"type": "ErrorLine", "text": "Error!"},
        }

        html = display._render_html()
        assert "thread_123" in html
        assert "Hello" in html
        assert "Error!" in html
        assert "❌" in html

    @patch("louieai.notebook.streaming.HAS_IPYTHON", True)
    @patch("louieai.notebook.streaming.display")
    @patch("louieai.notebook.streaming.update_display")
    def test_finalize_with_ipython(self, mock_update, mock_display):
        """Test finalize with IPython available."""
        display = StreamingDisplay(display_id="test_id")
        display.elements_by_id = {"1": {"type": "text", "text": "Test"}}

        display.finalize()

        # Should use update_display when display_id is set
        if display.display_id:
            mock_update.assert_called()
        else:
            mock_display.assert_called()

    @patch("louieai.notebook.streaming.HAS_IPYTHON", False)
    def test_finalize_without_ipython(self):
        """Test finalize when IPython is not available."""
        display = StreamingDisplay()
        display.elements_by_id = {"1": {"type": "text", "text": "Test"}}

        # Should not raise error
        display.finalize()

    def test_update_with_thread_id(self):
        """Test update with thread_id."""
        display = StreamingDisplay()

        data = {"dthread_id": "t_123"}
        display.update(data)
        assert display.thread_id == "t_123"

    def test_update_with_payload(self):
        """Test update with payload."""
        display = StreamingDisplay()

        data = {"payload": {"id": "1", "type": "text", "text": "Hello"}}
        display.update(data)
        assert "1" in display.elements_by_id
        assert display.elements_by_id["1"]["text"] == "Hello"

    def test_finalize_updates_display(self):
        """Test that finalize updates the display."""
        display = StreamingDisplay()
        display.thread_id = "test"
        display.elements_by_id = {"1": {"type": "text", "text": "Final"}}

        with patch("louieai.notebook.streaming.HAS_IPYTHON", False):
            # Should complete without error even without IPython
            display.finalize()

    def test_format_graph_element_dataset_id_locations(self):
        """Test different dataset_id locations in graph elements."""
        display = StreamingDisplay()

        # Test dataset_id in value
        elem1 = {"type": "graph", "value": {"dataset_id": "id_in_value"}}
        result1 = display._format_element(elem1)
        assert "id_in_value" in result1

        # Test dataset_id at root
        elem2 = {"type": "graph", "dataset_id": "id_at_root"}
        result2 = display._format_element(elem2)
        assert "id_at_root" in result2

        # Test fallback to id
        elem3 = {"type": "graph", "id": "fallback_id"}
        result3 = display._format_element(elem3)
        assert "fallback_id" in result3 or "Graph" in result3

    def test_untrusted_element_attributes_are_sanitized(self):
        """Server-controlled attributes and fallback text cannot inject HTML."""
        display = StreamingDisplay()

        graph = display._format_element(
            {"type": "GraphElement", "dataset_id": 'x" onload="alert(1)'}
        )
        assert ' onload="' not in graph
        assert "%22+onload%3D%22alert%281%29" in graph

        binary = display._format_element(
            {
                "type": "BinaryElement",
                "url": "javascript:alert(1)",
                "content_type": "application/pdf",
                "filename": '"><img src=x onerror=alert(1)>',
            }
        )
        assert "File unavailable" in binary
        assert "<img src=x" not in binary
        assert "&lt;img src=x" in binary

        image = display._format_element(
            {
                "type": "Base64ImageElement",
                "src": "data:image/svg+xml,<svg onload=alert(1)>",
                "width": '1; background: url("javascript:alert(1)")',
            }
        )
        assert "Image unavailable" in image
        assert "<img" not in image

        unknown = display._format_element(
            {"type": "<img src=x onerror=alert(1)>", "text": "<script>x</script>"}
        )
        assert "<script>" not in unknown
        assert "<img src=x" not in unknown
        assert "&lt;script&gt;x&lt;/script&gt;" in unknown

        display.thread_id = "<script>thread</script>"
        rendered = display._render_html()
        assert "<script>thread</script>" not in rendered
        assert "&lt;script&gt;thread&lt;/script&gt;" in rendered
