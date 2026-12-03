window.onload = function () {
    var div1 = document.getElementById("remote");
    var disX = 0;
    var disY = 0;

    function postAction(url, payload) {
        var options = {
            url: url,
            type: 'POST',
        };
        if (payload !== undefined) {
            options.data = {
                data: JSON.stringify(payload),
            };
        }
        $.ajax(options);
    }

    div1.onmousedown = function (e) {
        var evnt = e || event;
        var eleH = div1.offsetHeight;
        var eleW = div1.offsetWidth;
        disX = evnt.offsetX - div1.offsetLeft;
        disY = evnt.offsetY - div1.offsetTop;
        var moved = false;
        var x = disX;
        var y = disY;

        div1.onmousemove = function (moveEvent) {
            var ev = moveEvent || event;
            x = ev.offsetX - div1.offsetLeft;
            y = ev.offsetY - div1.offsetTop;
            if (x !== disX || y !== disY) {
                moved = true;
            }
        };

        div1.onmouseup = function () {
            if (moved) {
                postAction('/drag', {
                    'disX': (disX / eleW).toFixed(2),
                    'disY': (disY / eleH).toFixed(2),
                    'toX': (x / eleW).toFixed(2),
                    'toY': (y / eleH).toFixed(2),
                });
            } else if (disX || disY) {
                postAction('/click', {
                    'disX': (disX / eleW).toFixed(2),
                    'disY': (disY / eleH).toFixed(2),
                });
            }
            div1.onmousemove = null;
            div1.onmouseup = null;
        };

        return false;
    };

    $("#main-send").keydown(function (e) {
        if (e.keyCode == 13 && e.ctrlKey) {
            var content = $("#main-send").val();
            postAction('/send', { 'text': content });
            $("#main-send").val("");
        } else if (e.keyCode == 8 && e.ctrlKey) {
            postAction('/backspace');
        } else if (e.keyCode == 13 && e.shiftKey) {
            postAction('/enter');
            $("#main-send").val("");
        }
    });

    $("#connect-stream").click(function () {
        var content = $("#connect-input").val();
        postAction('/remote', { 'text': content });
        $("#remote").attr("src", 'http://127.0.0.1:' + content);
    });

    $(".home").click(function () {
        postAction('/home');
    });
    $(".lock").click(function () {
        postAction('/lock');
    });
    $(".screenshot").click(function () {
        postAction('/screenshot');
    });
    $(".reboot").click(function () {
        postAction('/reboot');
    });
    $(".rotation").click(function () {
        postAction('/rotation');
    });

    $("#size-range").on('input propertychange', function () {
        var size = $('#size-range').val();
        $('#remote').css({
            'width': size + '%',
            'height': size + '%'
        });
        $("#size-value").html("Source Size: " + size + '%');
    });
};
